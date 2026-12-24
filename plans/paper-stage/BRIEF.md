# Brief: paper-stage

size: standard
build-type: feature
prompt-token-budget: 150M

Build 2 of 6 of the graphics overhaul ("Paper Moon"). Build 1 (`paper-engine`) is merged and released:
`main` = `stable` = 35c53e5, the same files as 8dd4c1f, against which this brief was checked.

**One Standard build, no split, no open questions.** Everything below is settled. Plan it, stop once with
the approval card, and write no memo: where two ways are open, take the one that changes less of today's
code, and list it on the card as a default.

## How it runs

The plan is approved in the evening. The build then runs overnight in a session of its own, with nobody
there to answer. It sees only this brief, the spec and the repo. When it closes cleanly, a script runs the
tests once more and merges it into `main`. `stable` does not move, so no box changes.

- **Checks at the box come after the merge.** No `owner-step:` lines anywhere. The spec carries these four
  lines, each at the very start of its line:

after-merge: H1
after-merge: H2
after-merge: H3
after-merge: H4

- **No ssh, no deploy, no push to `stable`,** and nothing that needs a box, a phone or the owner.
- **Files are changed with Edit and Write only,** never by a script, `sed` or a heredoc, by any agent.
- **Tests run as a command of their own,** in the foreground, under 9 minutes each. Split what is longer.
- **Each finished step is committed on the build branch,** without pushing, and always before a stop.
- **Reuse the two checks of build 1** (`suite.py`, V1 and V2 in `plans/paper-engine/validation/`): copy them
  to this plan's folder and change names, requirement numbers, base count and the lists of what may
  change. They find their starting point from git; put no commit id of this build in them. Do not copy
  from `favorites`. The two test files of build 1 run with the late files, on a quiet machine.
- **Before the final validation** run the script's own test command once, as two commands, and fix what
  fails. It runs nearly all of `test/` in one process, so a test that leaves something behind shows up:
  1. `export HOME="$(mktemp -d)" PYTHONDONTWRITEBYTECODE=1 P=/Users/drayensor/.venvs/gizzstream/bin/python; $P -m pytest test -q -p no:cacheprovider --ignore=test/test_ui_polish.py`
  2. `export HOME="$(mktemp -d)" PYTHONDONTWRITEBYTECODE=1 P=/Users/drayensor/.venvs/gizzstream/bin/python; $P -m pytest test/test_ui_polish.py -q -p no:cacheprovider`

## At a fork, don't ask

| If this happens | Do this |
| --- | --- |
| A picture differs from its reference | The fault is in what the new code passes in (view, time, days) or in the packing. Fix that. Never change a reference, a tolerance or the drawing code to match. |
| A state in `samples.py` needs facts the app does not have | Compare with what `papermoon` draws for the view the app can make, and list the state in REPORT.md. |
| A new picture seems to be needed for a test | Draw it in the test from `papermoon`. Add no file under `test/reference/`: older tests pin that list. |
| `papermoon/` seems to need a change | Do it from outside, in `ui/paper.py`. Only if that cannot work: replace single lines one for one and list them in `ALLOWED_LINES` of `test_paper_engine.py`. |
| An older test fails | See if it fails at the merge base too. If yes: leave it, REPORT.md. If no: change the new code, not the test. |
| A test passes alone and fails with others | Find what leaks. If the new tests leak, clean up there. If an older file leaks, protect the new test from it. |
| A test with real time fails on a loaded Mac | Run that file again alone, up to 3 times. Then make the new test use the fake clock. Loosen no older limit. |
| Drawing on the Mac is slower than the goal of ruling 12 | Do not tune. Write the numbers in REPORT.md. Only H2 on the box decides. |
| Work of ruling 10 is late | Draw what is ready. The picture may be simpler for a moment; a control never waits. |
| The package's text, its code and this brief disagree | This brief, then the code, then the text. |
| Today's rules and `tools/hands.py` disagree on what a control does | Today's rules in `states.py`. `hands.py` decides only how it looks. |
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

This is the biggest visible change: choose a date, travel, hear the show. With `"look": "paper"` in
`ui.json`, the Dial, the flight, the landing, Playing in all its states and one full-screen scene
(the rose) are drawn by the new design. Menus and messages still look like today until build 3. A
box without the switch, the gift box included, stays exactly as it is.

## The design package (source of truth)

`plans/paper-engine/design/` (in the repo since build 1, never edited). For this build:
`SPEC-OVERHAUL.md` sections 2 to 5.3, 5.7, 6 (OV-38, OV-39), 7, 8 and 9; `COSTS.md`. `tools/hands.py`
is a working stand-in for the app: `Dial`, `Travel`, `Playing` and `Art` there show when each move
starts. The drawing code is `timemachine/ui/papermoon/`. Pictures: `test/reference/papermoon/`.
This brief wins over the package; the package's code wins over its text.

## Facts about the repo (read 2026-12-23 at 8dd4c1f, the same files as 35c53e5)

A line number that has moved is a fact to correct, not a stop. A fact that is gone is one to report.

- **What build 1 left ready.** `push.PaperRenderer` (30 a second, thread `ui-push`), `Frame.packed` (one
  finished (128, 160) RGB565 picture, which the renderer copies), `core.to565`, `tools/ui_look.py`,
  `ui_demo.py --look paper`. The run in answer 3 of `plans/paper-engine/REPORT.md` shows the pattern.
- **Every post begins a new run** (`Renderer._begin`). What must live on between posts (Dialer, Trip,
  stage, clocks) has to be carried over; today's runs use the renderer's `_shared` for that.
- **`waits_for` holds a request back** until a frame of the running one (`_defer`, `render.py:462`); today's
  Landing uses it. A paper Landing must reach the running trip at once instead.
- **The hold bar is drawn by the renderer** (`screens.hold_bar` in the top 17 rows, `BAR_BOX`), not by
  the run. `trip.hold` paints 24 rows, shadow included, and needs the stage.
- **`adapter.view` never fills `View.saved`**, and takes `kind` only as an argument. Fill `saved` outside:
  `dataclasses.replace(adapter.view(...), saved=...)`.
- **The docstring of `adapter.Posted` says to call `turn` for every post.** Ruling 3 says otherwise and wins.
- **`test_paper_engine.py` holds `papermoon/` equal to the delivered code** but for one listed line
  (`test_r20_each_module_is_the_delivered_one`: same files, same number of lines), and today's renderer equal to a frozen copy (`test_r2_...`).

- **Requests.** `ui/states.py` posts `Dial` (`_post_dial`, `:712`), `Travel` / `RandomTrip`
  (`_start_travel`, `:823`), `Landing` (`on_playing`, posted at `:413`), `Spin` (`_post_play`, `:945`),
  `Opening` and `Ambient` (`_open_ambient`, `:1289`), `Closing` (`_close_ambient`). Each request makes
  a run on the render thread (`ui/anim.py`). `app._Poster` (`app.py:66`) sits between the two.
- **The renderer finds some requests by name:** `Spin`, `Travel`, `Landing`, `Closing`, `Opening`
  (`render.py:498`, `anim.py:253`, `:297`, `:518`, `:700`). `Controller.on_slow_scene` acts on `Ambient`.
- **Healthy start.** `app.HEALTH_SCENES = ("Dial", "Spin")`: the updater's mark of a good start is
  written after a frame counted under one of these names. With no such name it is never written,
  and the updater takes a good update back.
- **The Dial posts one date twice.** On a turn `_post_dial(settled=False)` leaves the venue empty;
  0.25 s later (`VENUE_DELAY`) it posts again with it. `on_facts` may post the same date once more
  when a venue arrives. The heart comes only when settled. `lookup` gives the venue at once if known.
- **All bands.** `self._combined` is {year: shows} over every band and replaces `_year_counts`.
- **`ShowView`** (`screens.py:49`) has `sbd` and `mtx` but not the class from
  `showdata.classify`, nor whether the show plays from the card. `states.Tape` is the same.
- **Ahead of time.** `prebuild.Builder` runs jobs on `ui-prebuild`; `SceneWarm` makes a scene there;
  `App.warm_scene`, `App._warm` and `pre_for` / `pre_ahead` ask for them.
- **Notices.** "Favorite added" is a `Static` notice for `SAVED_SECONDS` (2.0).

## Rulings (settled; not memo choices)

1. **One controller.** `states.py` keeps one set of rules for both looks: same states, controls,
   timers, commands and tokens. The look decides only which run draws a request. Put the new runs in
   one new module (suggested: `ui/paper.py`), chosen at one place, not in many `if` lines.
2. **GZ-D-052. Names stay.** The paper runs count under today's names (`Dial`, `Travel`, `RandomTrip`,
   `Landing`, `Spin`, `Opening`, `Ambient`, `Closing`), so the healthy-start mark, the slow-scene guard
   and `stats()` keep working. A test proves the mark is written in the paper look.
3. **The Dial.** One `motion.Dialer` lives as long as Dials follow one another. A post with another
   date is one `turn(date, hot)`. **A post with the same date must not call `turn`**: that would
   start the moon's wait and the venue's words again 0.25 s after every click. It only replaces
   what is known about that date (venue, heart, tape count) in place. In the paper look the venue is
   posted at once when `lookup` has it. Select where nothing plays is `Dialer.blink()`, once, not
   today's four posts. All-bands mode gives the combined counts to the hills.
4. **The flight.** `Travel`, `RandomTrip` and `Landing` are one `trip.Trip`. A `Landing` does not start
   again, it tells the running trip that sound is ready; the trip then hands over to Playing without
   a cut. The street that falls away uses the Dial that was on. A flight with no Dial before it (a
   random show, a favorite, the tour, after "No Wi-Fi") has none. A `Landing` with no flight on the
   screen starts a trip that lands as soon as its shortest length allows. The landing waits until
   `Trip.prepare` is done; if that fails, it lands with pieces drawn live.
5. **Playing.** All states of the table in OV-28, with `motion.sign`, `lamp`, `notice` and `page`.
   Paused, stopped and ended are still pictures once the lamp has settled: nothing is drawn or sent
   after that (OV-3). A post that changes only song, place or progress never makes a new stage
   (OV-51, `adapter.stage`). Clocks (record, sign, weather) run on through posts.
6. **Two new facts in `ShowView` and `Tape`:** `kind` (the class from `showdata.classify`) and `saved`
   (this load plays from the box's own copy). Empty or false when not known; then the sign says less
   (OV-9). Today's screens ignore them and stay byte for byte the same.
7. **A saved show.** Holding Year shows the postmark on Playing and on the Dial (`favorites.py`,
   2.0 s, OV-34) with the texts of `SAVED_HINTS`. The postmark is made while Year is being held.
   A save that fails says "Couldn't add it" on the sign or in the Dial's two lines. Where the hold
   began on a screen the box has since left, today's rule for such notices stays.
8. **The art.** One scene in this build, `rose`, for every show and song. The moon opens into it and
   closes from it (OV-38), a song's name rises and sinks (OV-39), a new song keeps the scene and
   shows its name. `visuals`, `ambient_delay_s`, "any control closes it and acts" and the
   slow-scene guard as today. The old scenes, stencils and parades are not drawn in the paper look.
9. **Holds** use `trip.hold` over paper pictures. Over today's menus the hold bar stays today's. The
   renderer asks one place which bar to draw. It fills in the same 0.45 s, follows the same rules for
   `release` and a new post, and letting go brings back every row it covered.
10. **Made ahead** as the table of OV-48 says, all on `ui-prebuild`, never on the render thread:
    the stage at 0.45 s of flight, the Dial for the show that plays 1.2 s after Playing starts, the
    scene's first picture right after, the postmark while Year is held. A job nobody wants any more
    is dropped. A picture that is not ready never holds up a control.
11. **Between looks.** A paper screen next to one of today's (menu, notice, Loading) uses today's
    rule: at once after a hand, a short crossfade otherwise.
12. **Speed goal:** 29 a second or more on Dial, Travel, Playing and the rose with music playing. If H2
    misses it, `paper_fps` 20 is the way out for the owner, not a change of the design.
13. **Where a request turns into a paper one:** `app._Poster` is the suggested place, since every post
    of the controller passes it. The hand-over between posts lives in one object owned by `ui/paper.py`.

GZ-D-047 to GZ-D-051 are taken; GZ-D-052 is ruling 2. Newer ones start at GZ-D-057, because 053 to 056 are
kept for builds 3 to 6. The next free D number is D-652.
No other behaviour changes. With today's look, nothing changes at all.

## Owner setup before the build

None. The Mac stays awake and on power, with Docker and other heavy apps closed.

## Work (paths the build may touch)

release: timemachine/ui/
release: docs/
release: tools/
release: agents/
release: test/
Ungated: none
test-file: test/test_paper_stage.py

- `ui/papermoon/` stays as delivered (see the fork table for the one way out).
- Carried over from build 1: `App.on_shown`'s docstring says it runs on the renderer's thread; in the
  paper look that is `ui-push`. Correct the words.
- `ui/menus.py`, `ui/screens.py` (drawing), `ui/scenes.py`, `ui/records.py`, `ui/overlay.py`: drawing
  untouched. `screens.ShowView` gets the two fields of ruling 6.
- `docs/UI.md`: "The paper look". Also ARCHITECTURE.md, CODEMAP.md and CONTEXT.md where they go stale.

## Validation

- `Close limit: expected to exceed; Close cites the validator's run (R5).`
- **After-merge checks:** H1, H2, H3, H4, as `after-merge:` lines in the spec (see "How it runs").
- `test/test_paper_stage.py` takes at most 60 s.
- **Agent-run:** pytest over `test/`, read from JUnit XML; it passes only if
  `test/test_paper_stage.py` ran and nothing failed (planted pass). No network, fake clock. At least:
  - with today's look every existing test passes (unedited) and the posted requests are the same;
  - for each state of the Dial and of Playing in `tools/papermoon/samples.py`, the picture that
    goes from controller to panel matches its reference;
  - Dial: 30 clicks in a second give 30 turns and one turn of the moon; a second post of the same
    date moves nothing; a venue that comes 2 s late appears without a new turn; blink; no show;
    all bands; back to Playing after 30 s;
  - flight: load times 0.2, 1.3, 5 and 60 s; Stop and a knob turned in flight; a second show chosen
    in flight; No Wi-Fi and back; couldn't play; a prepare job that is slow and one that fails; a
    random show, a favorite of another band, the tour's next show;
  - Playing: pause, resume, stop, end, offline, seeking, a skip burst; 1,000 progress posts make one
    stage; paused sends no picture after the lamp settles;
  - saving: hold, postmark, heart, each hint, a failure, a hold let go early;
  - art: opens after the delay, name on a new song, each control closes it and acts, pause and end
    close it, a scene not ready, the guard turning art off;
  - the healthy-start mark is written with `look: paper` (ruling 2);
  - nothing of ruling 10 runs on `ui-renderer`; caches stay within their sizes over 500 shows.
- **Owner-run (human) checks, after the merge,** on unit 1 (Wi-Fi "This One", Sonos room "Office"). Log in
  with `caffeinate -i ssh drayensor@tm1.local`. The gift box is `tm2.local` and is never used for checks;
  write no IP address and no older name in any command. Deploy:
  `[ "$(hostname)" = tm1 ] && cd ~/gizzstream && git fetch origin && git checkout --detach origin/main && ~/tm-env/bin/pip install -e . -q && ~/tm-env/bin/python -c 'import json,os;p=os.path.expanduser("~/.timemachine_options.txt");d=json.load(open(p));d["UPDATE_BRANCH"]="main";json.dump(d,open(p,"w"),indent=1)' && sync && ~/tm-env/bin/python tools/ui_look.py paper`
  Use Menu > Restart, never pull the power. Print in REPORT.md the one command that shows late
  pictures, frames a second, temperature and memory for H2 and H3.

  | Check | sudo over SSH | At the box | Sound | Ethernet unplugged | Phone |
  | --- | --- | --- | --- | --- | --- |
  | H1 | no | yes | jack | no | no |
  | H2 | yes | yes | jack | no | no |
  | H3 | yes | yes | Sonos | no | no |
  | H4 | yes | yes | jack | no | no |

  - **H1 (the look):** dial, travel, land, pause, stop, seek, skip, save and remove a favorite, let the
    rose open and close it with a knob. Pass: it looks like what you passed in Vesper's test.
  - **H2 (beside the sound, jack):** a show from archive.org, 10 minutes of dialing while it plays,
    then an hour of the rose. Pass: no skipped sound, 29 a second or more, under 80 C, memory that
    stops growing.
  - **H3 (the same with a Sonos room):** 10 minutes. Pass: as H2, and the song's name keeps up.
  - **H4 (way back):** `ui_look.py now`: today's look is back. Then `paper` again.
  - A miss on speed or heat: try `ui_look.py paper --fps 20` and record both numbers. When
    all four are recorded: push `origin/main` to `stable`, then unit 1 back to `stable` with
    `look: paper` kept. If one fails, `stable` stays where it is and a fix build follows.

## Brief's list (answer each in REPORT.md, in this order)

1. Where the look is chosen, and how today's look is proven unchanged.
2. How a Dial post becomes a turn, an update or nothing.
3. How the landing learns that sound and stage are ready, and what happens if either is late.
4. What is made ahead, when, and how long each takes on the Mac.
5. Where `kind` and `saved` come from, for each kind of load.
6. Every change to `papermoon/`.
7. The commands for H1 to H4 and the way back to `stable`.
8. Every fork taken from the table, one line each.
