# Brief: paper-scenes

size: standard
build-type: feature
prompt-token-budget: 150M

Build 4 of 6 of the graphics overhaul ("Paper Moon"). Builds 1 to 3 are merged. This brief was checked on
2026-12-24 against the closed code of build 3 (8d7afff, pull request 24).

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
- **Reuse the two checks of build 3** (`suite.py`, V1 and V2 in `plans/paper-lists/validation/`): copy them
  to this plan's folder and change names, requirement numbers, base count and the lists of what may
  change. They find their starting point from git; put no commit id of this build in them. Do not copy
  from `favorites`. The base count is measured at the base
  (9,368 expected). The test files of builds 1 to 3 run with the late files, on a quiet machine.
- **Before the final validation** run these two commands once and fix what
  fails. They run nearly all of `test/` in one process, so a test that leaves something behind shows up:
  1. `export HOME="$(mktemp -d)" PYTHONDONTWRITEBYTECODE=1 P=/Users/drayensor/.venvs/gizzstream/bin/python; $P -m pytest test -q -p no:cacheprovider --ignore=test/test_ui_polish.py`
  2. `export HOME="$(mktemp -d)" PYTHONDONTWRITEBYTECODE=1 P=/Users/drayensor/.venvs/gizzstream/bin/python; $P -m pytest test/test_ui_polish.py -q -p no:cacheprovider`

## At a fork, don't ask

| If this happens | Do this |
| --- | --- |
| A picture differs from its reference | The fault is in what the new code passes in or in the packing. Fix that. Never change a reference, a tolerance or the drawing code to match. |
| A new picture seems to be needed for a test | Draw it in the test from `papermoon`. Add no file under `test/reference/`: older tests pin that list. |
| `papermoon/` seems to need a change | Do it from outside, in `ui/paper.py` or a new `ui/paper_art.py`. If that cannot work, leave that detail out and list it in REPORT.md. |
| An older test fails | See if it fails at the merge base too. If yes: leave it, REPORT.md. If no: change the new code, not the test. |
| A test in `test_paper_stage.py` or `test_paper_lists.py` holds that the art is always the rose (`paper.Rose`, `rose_for`, a job called "rose"), that a new song or 3 minutes keeps the scene, or that the guard turns the art off at the first slow scene | That was true until this build. Change that test, and only that part of it, to what this brief says. List each one in REPORT.md. No other older test changes. |
| A scene costs too much on the Mac | Measure and report it. The box decides (H1). Leave no scene out. |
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

The other fifteen full-screen scenes, and the rules for which one comes when. The owner kept all sixteen on
his box. Only with `"look": "paper"`; without it today's scenes stay as they are.

## The design package (source of truth)

`plans/paper-engine/design/`: `SPEC-OVERHAUL.md` section 6 (OV-35 to OV-41), `COSTS.md` (what each scene
takes to make), `KEEP-CHANGE-DROP.md` "Scenes". `tools/hands.py`, class `Art`. Code: `papermoon/program.py`
and the scene modules, all in the app since build 1. This brief wins over the package; the package's code
wins over its text.

## Facts about the repo (read 2026-12-24 at 8d7afff)

A line number that has moved is a fact to correct, not a stop.

- **What build 2 left.** `ui/paper.py`: `ArtPart` (:682) knows one scene, the rose. `Scene.rose_for`,
  `_ask_rose`, `rose_failed`, `_belong` and `_drop_rose` (:945 to :984) make it once for a show; `_bloom`
  draws its first picture at `ART_FROM` = 6.0. `_to_art` (:1130) only updates the view while art is on. The
  record opens from the moon; from the middle of the screen (`hands.Art`: x 80, y 64, r 8) is not built.
  `ArtPart.back` brings the art back from under a menu, open and with no record: build 3 relies on it.
- **Which scene, today.** `Controller._pick_scene`, `_ask_step`, `_melt`, `_poll_want`, `_step_ambient`
  (`states.py:1339` to `:1404`) use `viz.show_scenes`, `scenes.next_scene`, `scenes.other_scene`, a step every
  180 s (`AMBIENT_STEP`), `MELT_GAP` and `warm_for`, which `app.py:270` leaves out in the paper look. Only the
  Controller knows the position (`_elapsed`; 0 when it is not known) and all titles (`tape.titles`).
  `anim.Ambient` carries `step` and `scene`, today's name; the paper look ignores both. A field that is only
  for the paper look goes in as in GZ-D-058: out of comparison and print, None in today's look.
- **`program.py`** has `order`, `scene_for`, `cue`, `known`, `make`, `OLD`, `SCENES`; all pure but `make`.
  `scene_for` wants `n` from 1. Tried here: 15 scenes give the same picture for the same `t` whatever was
  drawn before, `liquid` does not (OV-36 allows it).
- **Six names are in both tables:** `tiedye`, `liquid`, `kaleido`, `tunnel`, `scope`, `scales`.
- **Owner's lists.** `settings._checked_field` (:93) and `_checked_cues` (:126) accept only names of
  `scenes.SCENES`. One unknown name drops the whole list, so today `["roses", "drive"]` is lost.
  `scenes.band_scenes` gives an owner's list on unchecked, and `viz.make_scene` raises for an unknown name.
- **Art packs.** `gallery.band_art` calls `artpack.pack_for` with its own `roots` (home, then the built-in
  ones). So `artpack.preview(root)`, which `tools/art_pack.py sheet` uses, does not reach Band art: the sheet
  would show the art of whoever runs it. It has to be led to `root` from outside, in the tool.
- **The guard.** `render._Guard` watches `run.watch` and calls `on_slow_scene("Ambient", fps)`: under 12 a
  second for its window. `Controller.on_slow_scene` turns all art off until the next start. A new `watch`
  object starts a new count. After that the scene still makes one unused rose for every show, because
  `visuals` does not know that the art is off.
- **The drive.** `road.Drive(st, stops)`, stops `[((m, d, y), venue line)]`. Stops with no venue read as the
  same place, and equal neighbors become one, so without venues the bus never gets anywhere.
  `App._snap.artists` has the bands of every date. `App._venue_of` gives a venue only when it has been read;
  `App._ask(iso)` has `ui-player` read one from the lists on the box, once a date (`FACTS_KEPT`).
- **`ui-prebuild`** (`prebuild.Builder`) takes jobs in the order they come, one at a time, and a job cannot be
  interrupted. Poured paint takes about 1.4 s on the box, Band art about 0.5 s, the others less.
- **References.** `test/reference/papermoon/` has the art in `S20a`, `S20b`, `S20c` and the strips `art-open`,
  `art-next`, `art-close`. The strips of the other scenes are not in the repo and need not be.

## Rulings (settled; not memo choices)

1. **`program.py` decides in the paper look** (OV-37): `order` once for a show, `scene_for` at the opening, at a
   new song and every 3 minutes of a song; None means stay. The Controller says when and with what (song,
   number of songs, title, seconds into it); the choice is one plain function that `app.py` hands it in the
   paper look, as it does with `warm_for`, so `states.py` imports nothing of `papermoon`. The seed is the one
   of the show's `Night`. The first scene follows the same rule: opening the art twice in one part of a song
   shows the same scene. After a seek the scene on show stays until the next step. Today's look keeps today's
   rules.
2. **Unknown position** counts as 0 seconds, as today: no deep list, no 3-minute step from it.
3. **GZ-D-054. Scene names.** `scenes` and `cues` in `ui.json` accept today's names and the sixteen new ones, in
   both looks. The paper look reads old names through `program.OLD`, a name in both tables as the new one.
   Today's look skips a name in `scenes` that only the paper look has (none left: the band's normal list) and
   ignores a cue row that names one. The file is never rewritten. A name in neither table still drops the
   field, as today.
4. **Made ahead.** On `ui-prebuild`, with its picture at 6.0 s: first the scene that an opening would show now,
   asked for where the rose is asked for today; once the art is open, the one of the next song (`hands.Art.plan`).
   A step to another scene asks for that one. Until it is ready the present scene stays (at the first opening:
   Playing). Only the newest wish is kept: older ones are cancelled. At most two made scenes are held beside
   the one on show.
5. **Controls go first.** The stage of a landing and the postmark go ahead of any scene that has not begun.
   A scene that has begun runs to its end, so none is begun while a flight is on.
6. **Every scene opens from the record** (OV-38): from the moon when the art opens, from the middle of the
   screen when it changes, in both cases with two still pictures. The song's name rises only for a new song,
   not at a 3-minute step. There is no melt. A control in the middle of an opening closes from what is on the
   screen. A cover over a changing scene ends the change: the new scene is there, open, when it goes.
7. **Art packs work as they are** (OV-40): the owner's pack before the built-in one, `replace` keeps the
   built-in drawings out, unused fields are read and ignored. A pack is read and fitted only on `ui-prebuild`.
   The limits on untrusted files stay.
8. **`art: false`** leaves Band art out of the show's list, the owner's cues included. The bouncing icon still
   uses the pack.
9. **The drive** gets this show and the next seven dates of its own band. Their venues are asked for with
   `App._ask`, one at a time and only when `ui-player` has nothing else to do, once the show plays and the
   drive is in its list or cues. The drive is made with what is known by then and waits for nothing. A date
   without a venue is left out of the stops, unless it is this show.
10. **A slow scene.** The guard's limit of 12 a second stays. In the paper look it leaves out that scene, for all
    shows, until the next start, and goes on to the next in the list. When three are out, the art is off until
    the next start, as today. A scene that cannot be made is passed over for that show only.
11. **With the art off,** by the switch or by ruling 10, no scene is made.
12. **`tools/art_pack.py sheet`** draws Band art and the bouncing icon in the paper look, from `root` and then the
    built-in packs, never from the home folder of whoever runs it. `--look now` gives today's sheet. `add`,
    `check` and `push` do not change.

GZ-D-054 is ruling 3; newer ones start at GZ-D-062. For D numbers, `grep` for the highest in `docs/` and
`plans/`, and go on from there. No other behaviour changes. With today's look, nothing changes but ruling 3.

## Owner setup before the build

None. Quit Docker and other heavy apps before validation.

## Work (paths the build may touch)

release: timemachine/ui/
release: tools/
release: docs/
release: agents/
release: test/
Ungated: none
test-file: test/test_paper_scenes.py

- `ui/overlay.py`, `ui/art/`, `ui/papermoon/`: not touched. `ui/scenes.py` and `ui/viz.py`: only what ruling 3
  needs, no drawing. No band artwork is added to the repo.
- `docs/UI.md`: "Adding a scene" gets the rule of OV-36 for the paper look; "Overrides", "Art packs" and "The paper
  look" get what changes. ARCHITECTURE.md where it goes stale.

## Validation

- `Close limit: expected to exceed; Close cites the validator's run (R5).`
- **After-merge checks:** H1, H2, H3, H4, as `after-merge:` lines in the spec (see "How it runs").
- `test/test_paper_scenes.py` takes at most 60 s.
- **Agent-run:** pytest over `test/`, read from JUnit XML; it passes only if `test/test_paper_scenes.py` ran and
  nothing failed (planted pass). No network, fake clock, `HOME` in a folder of its own. At least:
  - today's look: existing tests pass (unedited but for the ones the fork table names), all pictures of
    `test/reference/ui/` the same;
  - each of the sixteen scenes from the Controller to the panel is what `papermoon` draws for the same show and
    moment; the same picture whatever was drawn before (`liquid` excepted); memory that stops growing over
    2,000 pictures of each (longer runs are the owner's H4);
  - which scene: last song, each cue row and whole words only, the owner's cues first, deep list from 540 s,
    3-minute steps, never the same twice in a row, unknown position, a show of one song;
  - settings: old names, new names, mixed, unknown; both looks; the file unchanged after a save;
  - opening twice in one song gives one scene; ten songs skipped in 5 s make only what is needed; a scene
    that fails, or comes late, leaves the present one on;
  - a menu opened over a scene, over a changing scene and over one still being made, and closed again;
  - a landing asked for while a slow scene waits its turn is not held up by it;
  - packs: owner first, `replace`, broken files, no pack, `art: false`; no pack read on `ui-renderer`;
  - the drive: last show of a band, a band with one show, venues missing or late, two nights in one hall;
  - the guard: one, two and three slow scenes; no scene made with the art off;
  - `art_pack.py sheet` both ways, with other art in the home folder that must not show.
- **Owner-run (human) checks, after the merge,** on unit 1 (Wi-Fi "This One", Sonos room "Office"). Log in
  with `caffeinate -i ssh drayensor@tm1.local`. The gift box is `tm2.local` and is never used for checks;
  write no IP address and no older name in any command. Deploy:
  `[ "$(hostname)" = tm1 ] && cd ~/gizzstream && git fetch origin && git checkout --detach origin/main && ~/tm-env/bin/pip install -e . -q && ~/tm-env/bin/python -c 'import json,os;p=os.path.expanduser("~/.timemachine_options.txt");d=json.load(open(p));d["UPDATE_BRANCH"]="main";json.dump(d,open(p,"w"),indent=1)' && sync && ~/tm-env/bin/python tools/ui_look.py paper`
  Use Settings > Restart, never pull the power.

  | Check | sudo over SSH | At the box | Sound | Ethernet unplugged | Phone |
  | --- | --- | --- | --- | --- | --- |
  | H1 | yes | no | no | no | no |
  | H2 | no | yes | jack | no | no |
  | H3 | no | yes | jack | no | no |
  | H4 | yes | no | jack | no | no |

  - **H1 (speed, about 3 minutes):** with the app stopped, `tools/papermoon/bench.py`, then the app started
    again. Pass: every scene 25 ms or less in the middle.
  - **H2 (your art):** a Dead and a Gizz show until Band art and the icon have come. REPORT.md names a song and
    show for each, so nobody has to wait for them. Pass: your own pictures, cut through the paper, and your icon.
  - **H3 (Gizz colors):** a 2017 and a 2022 show in the art. The owner has not seen the album colors in the scenes
    yet. Pass: he likes them.
  - **H4 (a night):** tour mode on the jack with the art on, overnight, with a line of numbers each minute
    written to a file. Pass: 29 a second or more, under 80 C, no scene left out by the guard, memory that levels off.
  - When all four are recorded: push `origin/main` to `stable`, then unit 1 back to `stable` with `look: paper`
    kept. If one fails, `stable` stays where it is and a fix build follows.

## Brief's list (answer each in REPORT.md, in this order)

1. The path from a new song to the scene on the screen, and which thread does what.
2. The order of jobs on `ui-prebuild`, and the longest wait of a job that a control needs.
3. How old and new scene names are read in each look.
4. What each scene takes to make and to draw on the Mac.
5. What happens to a slow scene, and to one that cannot be made.
6. Every change to `papermoon/` (there should be none).
7. The commands for H1 to H4 and the way back to `stable`.
8. Every older test that changed, with the old and the new claim, and every fork taken.
