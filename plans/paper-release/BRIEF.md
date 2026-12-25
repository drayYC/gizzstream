# Brief: paper-release

size: standard
build-type: feature
prompt-token-budget: 110M

Build 5 of 6 of the graphics overhaul ("Paper Moon"). Builds 1 to 4 are merged. This brief was checked on
2026-12-24 against the closed code of build 4 (5eda4b5, pull request 25).

**One Standard build, no split, no open questions.** Everything below is settled. Plan it, stop once with
the approval card, and write no memo: where two ways are open, take the one that changes less of today's
code, and list it on the card as a default.

## How it runs

After the approval the build runs to its end without questions. When Close says ready, the owner merges
it into `main` with a merge commit. `stable` does not move until the checks at the box have passed.

- **Checks at the box come after the merge.** No `owner-step:` lines anywhere. The spec carries these four
  lines, each at the very start of its line:

after-merge: H1
after-merge: H2
after-merge: H3
after-merge: H4

- **No ssh, no deploy, no push to `stable`** in the build.
- **Files are changed with Edit and Write only,** never by a script, `sed` or a heredoc, by any agent.
- **Tests run as a command of their own,** in the foreground, under 9 minutes each. Split what is longer.
- **Each finished step is committed on the build branch,** without pushing, and always before a stop.
- **Reuse the two checks of build 4** (`suite.py`, V1 and V2 in `plans/paper-scenes/validation/`): copy them
  to this plan's folder and change names, requirement numbers, base count and the lists of what may
  change. They find their starting point from git; put no commit id of this build in them. Do not copy
  from `favorites`. The base count is measured at the base
  (9,668 expected). The test files of builds 1 to 4 run with the late files, on a quiet machine.
- **Before the final validation** run these two commands once and fix what
  fails. They run nearly all of `test/` in one process, so a test that leaves something behind shows up:
  1. `export HOME="$(mktemp -d)" PYTHONDONTWRITEBYTECODE=1 P=/Users/drayensor/.venvs/gizzstream/bin/python; $P -m pytest test -q -p no:cacheprovider --ignore=test/test_ui_polish.py`
  2. `export HOME="$(mktemp -d)" PYTHONDONTWRITEBYTECODE=1 P=/Users/drayensor/.venvs/gizzstream/bin/python; $P -m pytest test/test_ui_polish.py -q -p no:cacheprovider`

## At a fork, don't ask

| If this happens | Do this |
| --- | --- |
| A picture differs from its reference | The fault is in what the new code passes in or in the packing. Fix that. Never change a reference, a tolerance or the drawing code to match. |
| A new picture seems to be needed for a test | Draw it in the test from `papermoon`. Add no file under `test/reference/`: older tests pin that list. |
| `papermoon/` seems to need a change | Do it from outside, in `ui/`. If that cannot work, leave that detail out and list it in REPORT.md. |
| An older test fails | See if it fails at the merge base too. If yes: leave it, REPORT.md. If no: change the new code, not the test. |
| An older test holds that a missing, unreadable or unknown `look` is today's look, that `ui_look.py now` takes the key out, that the phone page has the colors of `ui/theme.py`, that a load is given up after 20 s, or that a switch to the jack is one `seek_to` and a `play` | That was true until this build. Change that test, and only that part of it, to what this brief says. List each one in REPORT.md. No other older test changes: one that needs today's look and does not ask for it gets it in its rig, not in its claims. |
| A test passes alone and fails with others | Find what leaks. If the new tests leak, clean up there. If an older file leaks, protect the new test from it. |
| A test with real time fails on a loaded Mac | Run that file again alone, up to 3 times. Then make the new test use the fake clock. Loosen no older limit. |
| The package's text, its code and this brief disagree | This brief, then the code, then the text. |
| Today's rules and `tools/hands.py` disagree on what a control does | Today's rules in `states.py`. |
| A fact or line number here is wrong | Use what the code says, correct it in the spec, go on. |
| A path outside the release list seems needed | Do without it and note it in REPORT.md. |
| A scripted edit is denied | Make it once with Edit or Write. |
| Any other call is denied | Do not repeat it and do not work round it. If the build can be finished without it, leave it out and say so in REPORT.md. |
| A review finds something minor | Fix it if it is quick and inside the spec, else REPORT.md. |
| Something else is open | The choice that leaves today's look and the controls as they are. Note it in AMENDMENTS.md. |

**Only these stop the build:** today's look would change; a requirement still fails after three honest
tries; a denied call without which the build cannot be finished; the token budget is reached; files
of the owner would be lost. Commit first, then say in one paragraph what is missing.

## Why

Both boxes get the new look: it becomes what a box shows when nothing says otherwise. The gift box
changes once, here, with everything finished, and nobody is there to help it. So a box on which the new
look cannot start must still come up, and a slow night at archive.org must not look like a fault. The phone
page for Wi-Fi setup takes on the colors.

## The design package (source of truth)

`plans/paper-engine/design/`: `SPEC-OVERHAUL.md` OV-54 and Appendix A, `BUILD-ORDER.md` build 5.

## Facts about the repo (read 2026-12-24 at 5eda4b5)

A line number that has moved is a fact to correct, not a stop.

- **`look`** is read in `ui/settings.py` (:209): `paper` only for that exact text. `load` returns plain
  `Settings()` early when the file is missing or cannot be read. `Settings.look` is "now" by default (:52), and
  many older tests make `Settings()` themselves and expect today's look.
- **`save`** never writes `look` or `paper_fps` from the settings; it keeps the lines that are on disk (:266).
- **`settings.look` is asked in three places:** `app.main` (:1411, chooses the renderer), `App.__init__` (:262,
  chooses `paper.Front`, the menu order and the scenes), and the loader (:588, `push.freeze_memory`).
  `push.prepare(settings)` in `main` is the first thing that loads the drawing code.
- **A picture that fails later** is handled since builds 2 and 3: the request is dropped, or a list is shown
  in today's look. Nothing yet catches a paper look that cannot start at all: the program ends, `systemd` starts
  it again, and so on.
- **`tools/ui_look.py`** imports nothing of the package. Its `now` takes `look` and `paper_fps` out.
- **An old `fps_cap` of 20** in `ui.json` is today's look's; the paper look has `paper_fps`, 30 by default (GZ-D-050).
- **The phone page** is made in `timemachine/wifi/web/layout.py`, served only while the box's own hotspot is up. No show
  plays then. That package must not import the UI, so its six colors (`BLACK`, `INK`, `MUTE`, `FAINT`, `OFF`, `AMBER`)
  are repeated by hand, and `test_wifi_web.py:417` holds them equal to `ui/theme.py`.
- **An update** (`timemachine/updater.py`): new code, restart, a healthy-start mark, or back to the version before.
  The mark needs a picture of the Dial or of Playing on the panel.
- **README.md** has no picture of the screen. `test/reference/papermoon/` holds no band artwork, but `S12-info.png`
  shows a sample Wi-Fi name and hardware address that must not be used in the README.
- **Memory.** Unit 2 has 1 GB, unit 1 has 2 GB. On unit 1 the whole app, with music, was at 440 to 500 MB in the paper
  look of build 2.

## Rulings (settled; not memo choices)

1. **GZ-D-055. Paper is the default.** A missing `ui.json`, a broken one, a missing `look`, or any value that is not
   exactly `now`, is the paper look; a wrong value gets one log line. `"look": "now"` gives today's look in full, menu
   order included. The app never writes the key. `load` decides this; the default of the bare class may stay.
2. **`tools/ui_look.py`:** `now` writes `"look": "now"`, `paper` takes the key out. `paper_fps` as before: `now` takes it
   out, `paper --fps` writes it. The line it prints says what the box showed before and shows now.
3. **If the paper look cannot start,** the box starts in today's look by itself. Before the renderer is made, `main`
   does one trial: it loads the drawing code and the fonts and draws one Dial into memory, down to the bytes for the
   panel. If anything in that raises, there is one log line (`paper: cannot start, today's look instead: ` and the kind
   of error), the settings in memory say `now` for this run, and all three places above follow. The file is not
   changed, so the next start tries again. What the trial has drawn is kept where the app can use it; it may add at
   most 0.5 s to a start on the Mac.
4. **The phone page** uses fixed colors of the paper look, because no show plays during setup: ground, ink and amber
   from Appendix A ("Fixed colors" and the gel `canyon`). Every text has a contrast of 4.5 to 1 or more. Same fields,
   words, addresses and behaviour; no files or fonts from outside. The test that holds the colors equal compares with
   `papermoon` from now on.
5. **`MALLOC_ARENA_MAX`** is not set in this build. H2 measures memory first.
6. **Docs:** `docs/UI.md` describes the paper look as the look, today's under "The earlier look", with nothing about it
   lost: build 6 needs it. The README gets three pictures from `test/reference/papermoon/screens/`: `S04b-dial`,
   `S06a-playing` and `S10a-menu`, linked where they are.
7. **GZ-D-065. A slow show gets more time.** On 2026-12-24 archive.org took up to 17 s to begin sending a song. Several
   shows said "This show didn't load" and began to play a second or two later. `NO_AUDIO` becomes 60 s, in both looks
   and in all its uses, the quiet load of tour mode too. In the paper look a flight that has lasted 15 s says "Still
   loading" on the band line, in place of the band's name or of "Random show", until it lands (`trip.Trip.label`,
   set from outside); nothing else of the flight changes. An error that the player reports, and a lost Wi-Fi, are
   shown at once, as today. Every control does in a long flight what it does in a short one. A show whose sound comes
   after the message still plays, as today.

8. **GZ-D-066. A show keeps its place when it moves to the jack.** On 2026-12-24 a switch from the Office to "This box"
   during the first song started that song over. `App._do_switch` loads the show in the jack's player and calls
   `_restore`, which calls `GDPlayer.seek_to` at once. For another track that one sleeps 5 s; for track 0, already the
   current one, it does not wait, `duration` is still None, the comparison raises, the error is only logged, and the
   song plays from 0:00. A slow archive.org can do the same to any track. From now on `_restore` for the jack sets the
   track, waits until mpv knows that track's `duration` (at most 30 s, in steps, with the app's clock), seeks, and only
   then plays. If the wait runs out or the seek fails, the track plays from its start, with one log line. A paused show
   stays paused at its place. The fix is in `timemachine/ui/`; `GD.py` is not changed. Both looks get it.

GZ-D-055 is ruling 1, GZ-D-065 is ruling 7, GZ-D-066 is ruling 8; newer ones start at GZ-D-067. For D numbers, `grep` for the highest in `docs/` and `plans/`, and
go on from there. No other behaviour changes. With `"look": "now"`, nothing changes but the 60 s of ruling 7 and the place kept in ruling 8.

## Owner setup before the build

None. Quit Docker and other heavy apps before validation.

## Work (paths the build may touch)

release: timemachine/ui/
release: timemachine/wifi/web/
release: tools/
release: docs/
release: README.md
release: agents/
release: test/
Ungated: none
test-file: test/test_paper_release.py

- `ui/papermoon/`, `updater.py`, the service files: not touched.

## Validation

- `Close limit: expected to exceed; Close cites the validator's run (R5).`
- **After-merge checks:** H1, H2, H3, H4, as `after-merge:` lines in the spec (see "How it runs").
- `test/test_paper_release.py` takes at most 60 s.
- **Agent-run:** pytest over `test/`, read from JUnit XML; it passes only if `test/test_paper_release.py` ran and
  nothing failed (planted pass). No network, fake clock, `HOME` in a folder of its own. At least:
  - no file, a broken file, no key, `paper`, `now`, `Now`, a number, null: the right look, the right log line, and
    the file unchanged after a save;
  - with `now`: all pictures of `test/reference/ui/` the same, 15 menu rows, and `papermoon` never loaded;
  - each way the paper look can fail to start (its import, a missing font, an error in the drawing, one in the
    packing) ends in today's Dial on the panel, today's menu, and the healthy mark;
  - an old box's `ui.json` (with `"fps_cap": 20` and scene names of today) starts in paper at 30 a second;
  - `ui_look.py` both ways, from every state of the file, and there and back;
  - a slow show: sound at 14, 16, 25, 59 and 61 s, for a chosen show, a random one, one from the tape list and one of
    tour mode; "Still loading" from 15 s on; each control in a flight of 30 s; an error at 5 s and at 30 s;
  - a switch from a room to the jack, with `GDPlayer.seek_to`'s real behaviour on a fake mpv whose `duration` is None for
    0, 3, 12 and 40 s: on the first track, a middle one and the last, playing and paused; the same after a switch that
    failed and went back to the jack;
  - the phone page: the same fields and words as before, contrast, nothing asked from outside.
- **Owner-run (human) checks, after the merge,** on unit 1 (Wi-Fi "This One", Sonos room "Office"). Log in
  with `caffeinate -i ssh drayensor@tm1.local`. The gift box is `tm2.local` and is never used for checks;
  write no IP address and no older name in any command. Deploy:
  `[ "$(hostname)" = tm1 ] && cd ~/gizzstream && git fetch origin && git checkout --detach origin/main && ~/tm-env/bin/pip install -e . -q && ~/tm-env/bin/python -c 'import json,os;p=os.path.expanduser("~/.timemachine_options.txt");d=json.load(open(p));d["UPDATE_BRANCH"]="main";json.dump(d,open(p,"w"),indent=1)' && sync && ~/tm-env/bin/python tools/ui_look.py paper`
  Use Settings > Restart, never pull the power.

  | Check | sudo over SSH | At the box | Sound | Ethernet unplugged | Phone |
  | --- | --- | --- | --- | --- | --- |
  | H1 | no | yes | jack | no | no |
  | H2 | yes | yes | jack | no | no |
  | H3 | no | yes | no | yes | yes |
  | H4 | no | yes | jack and Sonos | no | no |

  - **H1 (what the gift box will do), before the deploy line above:** on the version from before the merge, run
    `tools/ui_look.py now`, so that the box has no `look` line and shows today's look. Set `UPDATE_BRANCH` to `main` and
    use Update in today's menu. Pass: it comes back in the paper look by itself and is not undone.
  - **H2 (memory of unit 2, a night):** with `total_mem=1024` in `/boot/firmware/config.txt`, tour mode on the jack and
    the art on, a line of numbers each minute written to a file. REPORT.md has every command, also the one that
    takes the setting out again. Pass: no restart of the app, 200 MB or more available all night, 29 a second or more.
  - **H3 (phone):** Settings > Wi-Fi with your phone. Pass: the page matches the box, reads well and works.
  - **H4 (speaker):** in the first song of a show, a minute in, change to the Office and back to This box from the menu.
    Again in the third song. Pass: the song carries on each time, within a few seconds of where it was.
  - When all four are recorded, **unit 1 stays on it for two days before** `origin/main` is pushed to `stable`, because
    that push is what changes the gift box at its next update. If one fails, a fix build follows first.

## Brief's list (answer each in REPORT.md, in this order)

1. What a box shows for every possible `look`.
2. What happens, step by step, when the paper look cannot start.
3. What the trial costs at a start on the Mac.
4. What the owner of unit 2 will notice, in five plain sentences they can be sent.
5. The commands for H1 to H4 and the way back.
6. Every older test that changed, with the old and the new claim, and every fork taken.
