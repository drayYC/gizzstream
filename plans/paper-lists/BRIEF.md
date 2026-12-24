# Brief: paper-lists

size: standard
build-type: feature
prompt-token-budget: 150M

Build 3 of 6 of the graphics overhaul ("Paper Moon"). Builds 1 and 2 are merged: `main` = 945c356,
against which this brief was checked on 2026-12-24.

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
- **Reuse the two checks of build 2** (`suite.py`, V1 and V2 in `plans/paper-stage/validation/`): copy them
  to this plan's folder and change names, requirement numbers, base count and the lists of what may
  change. They find their starting point from git; put no commit id of this build in them. Do not copy
  from `favorites`. The test files of builds 1 and 2 run with the late files, on a quiet machine.
- **Before the final validation** run these two commands once and fix what
  fails. They run nearly all of `test/` in one process, so a test that leaves something behind shows up:
  1. `export HOME="$(mktemp -d)" PYTHONDONTWRITEBYTECODE=1 P=/Users/drayensor/.venvs/gizzstream/bin/python; $P -m pytest test -q -p no:cacheprovider --ignore=test/test_ui_polish.py`
  2. `export HOME="$(mktemp -d)" PYTHONDONTWRITEBYTECODE=1 P=/Users/drayensor/.venvs/gizzstream/bin/python; $P -m pytest test/test_ui_polish.py -q -p no:cacheprovider`

## At a fork, don't ask

| If this happens | Do this |
| --- | --- |
| A picture differs from its reference | The fault is in what the new code passes in (view, rows, time) or in the packing. Fix that. Never change a reference, a tolerance or the drawing code to match. |
| A state in `samples.py` needs facts the app does not have | Compare with what `papermoon` draws for the view the app can make, and list the state in REPORT.md. |
| A new picture seems to be needed for a test | Draw it in the test from `papermoon`. Add no file under `test/reference/`: older tests pin that list. |
| `papermoon/` seems to need a change | Do it from outside, in `ui/paper.py`. Only if that cannot work: replace single lines one for one and list them in `ALLOWED_LINES` of `test_paper_engine.py`. |
| An older test fails | See if it fails at the merge base too. If yes: leave it, REPORT.md. If no: change the new code, not the test. |
| A test in `test_paper_stage.py` says that a menu, a list or a message in the paper look stays today's, or that the controller posts the same in both looks | That was true until this build. Change that test, and only that part of it, to what this brief says. List each one in REPORT.md. The same for the label of a random favorite. No other older test changes. |
| A text does not fit | Use what the table of long words in section 9 says. Never shrink below its sizes, never cut in the middle of a word. |
| A list row or a message has no example in the package | The nearest one of the same kind, with the same pieces. List it in REPORT.md. |
| A test passes alone and fails with others | Find what leaks. If the new tests leak, clean up there. If an older file leaks, protect the new test from it. |
| A test with real time fails on a loaded Mac | Run that file again alone, up to 3 times. Then make the new test use the fake clock. Loosen no older limit. |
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

Every list, question and message gets the new look, so that with `"look": "paper"` no screen of the
old one is left but the plain "Screen trouble". A box without the switch stays exactly as it is.

## The design package (source of truth)

`plans/paper-engine/design/`: `SPEC-OVERHAUL.md` sections 5.4 to 5.7 and 9 (every text on the box, and
what happens to long words). `tools/hands.py`: `List` and the classes below it, `Page`, `Volume`,
`Confirm`. Code: `papermoon/lists.py`, `messages.py`, `favorites.py`, `adapter.items`. This brief
wins over the package; the package's code wins over its text.

## Facts about the repo (read 2026-12-24 at 945c356)

A line number that has moved is a fact to correct, not a stop.

- **What build 2 left.** `ui/paper.py`: `Front` (on `ui-app`) turns the requests in `KINDS` into `Screen`
  requests and lets all others go on as they are; `Scene` (on `ui-renderer`) has one `Part` on at a time;
  `Job` is work for `ui-prebuild`. `Static.about` already carries what a save notice says.
- **A foreign request drops the scene** (`Front._queued`: `put(drop=True)`), and `Screen`s do not
  crossfade with one another. A list over Playing must not lose the stage under it: the way back is quick.
- **The hold bar** over a request that is not a `Screen` is today's; over a `Screen` it is `Scene.held`.
- **The controller does not know the look.** `ui.json` is read into `Settings.look` at the start.
- **`RandomTrip` does not say** whether the show is a random favorite; `Scene._to_flight` always writes
  "Random show".
- **`test_paper_engine.py` holds `papermoon/` equal to the delivered code,** line for line.

- **Lists carry a picture, not their rows.** Menu, Tapes, Bands, Confirm, Info, Volume, Notice and the
  setup code are posted as `Static(name, draw)` with a function that draws today's screen
  (`states.py:907`, `:1105`, `:1147`, `:1420`, `:1488`, `:1657` to `:1674`, `:1902`). Only `ListMenu` (Artist,
  Speaker) and `Collecting` carry data.
- **Menu.** `menus.MAIN` has 15 rows, `LEVELS` 11 levels. `Controller._row_<action>` runs a row,
  `menus.main_rows` makes values and which rows are muted. Volume is muted in a Sonos room, Tapes
  under two tapes and for a band that is not chosen, This day with no show today.
- **Idle.** Levels close after 30 s (`MENU_IDLE`), Info after 60 s, Tapes and Bands after 30 s.
- **Messages.** `NOTICES` and `show_notice` in `states.py`; `Boot` with a title is used for starting,
  updating, restarting and Wi-Fi setup; `ShutDown` runs 40 frames, then the light fades 0.6 s, and
  the power-off waits `SHUTDOWN_SECONDS` (2.6). Restart waits for `on_shown` of its own request.
- **Setup.** The code and its words take turns every 6 s (`SETUP_SWAP`). The matrix comes from
  `timemachine/wifi/qr.py`.
- **Update** texts come from `release.STATUS_TEXTS`; final ones are `FINAL_TEXTS`.
- **Favorites rows** come with `state` waiting, saving (with `pct`), full, streams or saved.

## Rulings (settled; not memo choices)

1. **Requests carry data.** Each `Static` above gets a field with its rows, chosen row, title and texts,
   out of comparisons like `about`; `draw` stays as it is. With today's look the picture and the push are
   the same bytes as before. The paper look draws from the field, in new parts of `Scene`. If
   `ui/paper.py` would grow past about 1,500 lines, the new parts go into `ui/paper_lists.py`.
2. **GZ-D-053. The menu of the paper look** has ten rows in this order: Random show, This day,
   Favorites, Artist, Tapes, Speaker, Volume, Tour mode, Settings, Back. Settings is a new level:
   Visuals, Wi-Fi, Info, Update, Restart, Shut down, Back. What a row does, when it is muted, and all
   timers stay. Month in Settings goes back to the menu on its Settings row, Stop closes; Info,
   Update, the Wi-Fi question and a refused restart lead back to Settings. The controller is told the look once,
   when it is made; the order of the rows and their level are data in `menus.py`, not many `if` lines. A box without favorites has
   no Favorites row. The gift box keeps the 15 rows of today until build 5.
3. **One list** (`lists.rows`) for the menu, settings, This day, bands of a date, tapes, artists,
   speakers, favorites and questions, moved by `motion.roll`. A post with another chosen row goes on
   from where the highlight is; it never waits. Rows that change while the list is open (venues,
   rooms, copies) keep the row you are on.
4. **Colors of a row** (OV-31): artists, This day, bands and favorites wear their own show's look,
   made one at a time when a row is first reached (`lists.Looks`). Bands without a date use
   `adapter.face` with the years of `theme`.
5. **Messages** use the texts of the table in section 9, word for word. A text the table lacks (list
   them in REPORT.md) is written in the same plain way: sentence case, a small line, a foot line.
   `adapter.sentence` is only for a row's name.
6. **Messages move, so they are runs.** How long a message stays and what closes it do not change. When
   the moon lies still, nothing more is drawn. "Busy" messages run on, and a new status under the
   same title does not start the bus again.
7. **Shutting down and restarting:** the moon sets in 2.0 s, then the light goes. The power-off and the
   reboot wait as today, and Restart still waits until its own first picture is on the panel. If the
   box refuses, the light comes back with the message.
8. **The Wi-Fi code** is the matrix as it is on a plain white card (OV: 3 px a square, 2 above 33
   squares, a margin of 4). Never dimmed, never moved, never under a hold strip.
9. **Collecting:** one moon for each band to load, lit when its shows are in, at most one every 0.15 s
   and never ahead of the loader (D-644).
10. **Screen trouble** stays today's plain screen in both looks, and needs nothing from `papermoon`.
11. **An error in a paper screen** drops that request as today. If it is a list or a question, today's
    picture of the same data is shown instead, so a menu can always be used, with one log line.
12. **Not to be split.** Half a menu in paper looks like a mistake.
13. **A random favorite** says "Random favorite" on the band line in flight (section 5.2), a random show
    "Random show". `RandomTrip` gets a field for it, out of comparisons.

GZ-D-053 is ruling 2. GZ-D-057 is taken; newer ones start at GZ-D-058. For D numbers, `grep` for the
highest in `docs/` and `plans/`, and go on from there. No other behaviour changes. With
today's look, nothing changes at all: 15 rows, today's texts, today's pictures.

## Owner setup before the build

None. Quit Docker and other heavy apps before validation.

## Work (paths the build may touch)

release: timemachine/ui/
release: docs/
release: tools/
release: agents/
release: test/
Ungated: none
test-file: test/test_paper_lists.py

- `timemachine/wifi/`, `updater.py`, `favorites.py`: not touched.
- `ui/papermoon/` stays as delivered (see the fork table for the one way out).
- `docs/UI.md`: "The menus" (both orders) and "The paper look"; ARCHITECTURE.md where it goes stale.

## Validation

- `Close limit: expected to exceed; Close cites the validator's run (R5).`
- **After-merge checks:** H1, H2, H3, H4, as `after-merge:` lines in the spec (see "How it runs").
- `test/test_paper_lists.py` takes at most 60 s.
- **Agent-run:** pytest over `test/`, read from JUnit XML; it passes only if
  `test/test_paper_lists.py` ran and nothing failed (planted pass). No network, fake clock. At least:
  - today's look: existing tests pass (unedited but for the ones the fork table names), all pictures of `test/reference/ui/` the same;
  - paper look: every list and message of `samples.py` from the controller to the panel matches its
    reference; every state the controller can post has a paper screen (walk all states and levels);
  - the menu: each row from each origin runs what it ran before; Settings in and out; muted rows
    skipped; 30 s idle from each level; music controls in a menu;
  - long lists: 26 artists, 40 favorites, 1 tape, 60 tapes, empty This day; a spin of 40 clicks;
    rooms that arrive while the knob turns; copies that go on while the list is open;
  - every text of section 9 fits (`check.py states`), with a Wi-Fi name of 32 letters, the longest
    room name Sonos allows, and an unknown band;
  - messages: end of motion sends nothing more; new status, same bus; refused shutdown and restart;
  - the code on the card gives back its own text when read by a decoder in the test (if none is
    installed, compare every square with the matrix), and its margin is 4 white squares;
  - a menu opened over Playing, the rose and the Dial and closed again: the right screen comes back at
    once, and no knob turn is lost while it opens or closes;
  - a paper list that raises falls back to today's picture and can still be used.
- **Owner-run (human) checks, after the merge,** on unit 1 (Wi-Fi "This One", Sonos room "Office"). Log in
  with `caffeinate -i ssh drayensor@tm1.local`. The gift box is `tm2.local` and is never used for checks;
  write no IP address and no older name in any command. Deploy:
  `[ "$(hostname)" = tm1 ] && cd ~/gizzstream && git fetch origin && git checkout --detach origin/main && ~/tm-env/bin/pip install -e . -q && ~/tm-env/bin/python -c 'import json,os;p=os.path.expanduser("~/.timemachine_options.txt");d=json.load(open(p));d["UPDATE_BRANCH"]="main";json.dump(d,open(p,"w"),indent=1)' && sync && ~/tm-env/bin/python tools/ui_look.py paper`
  Use Settings > Restart, never pull the power.

  | Check | sudo over SSH | At the box | Sound | Ethernet unplugged | Phone |
  | --- | --- | --- | --- | --- | --- |
  | H1 | no | yes | jack | no | no |
  | H2 | no | yes | no | yes | yes |
  | H3 | no | yes | no | no | no |
  | H4 | no | yes | jack and Sonos | no | no |

  - **H1 (lists):** the menu and every row of it, Settings, artists end to end, tapes, This day,
    favorites, a random favorite, volume. Pass: right place, right words, no late answer.
  - **H2 (Wi-Fi):** Settings > Wi-Fi, scan the code with your phone, join again. Pass: the phone
    reads the code at the first try.
  - **H3 (power and update):** Settings > Update, Restart, then Shut down. Pass: right messages, the
    box comes back from the restart, and it goes dark before the power goes.
  - **H4 (speaker):** change to the Office and back from the menu while a show plays.
  - When all four are recorded: push `origin/main` to `stable`, then unit 1 back to `stable` with
    `look: paper` kept. If one fails, `stable` stays where it is and a fix build follows.

## Brief's list (answer each in REPORT.md, in this order)

1. The requests that now carry data, and how today's pictures are proven the same.
2. The two menus: where the order is kept, and where each way back leads.
3. Texts that the table did not have, and what was written.
4. How a list keeps your row while its rows change.
5. What happens when a paper screen cannot be drawn.
6. Every change to `papermoon/`.
7. The commands for H1 to H4 and the way back to `stable`.
8. Every older test that changed, with the old and the new claim, and every fork taken.
