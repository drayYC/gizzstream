---
brief: plans/paper-scenes/BRIEF.md
briefSha256: 0dec1e56037d3eea941190ba78c69d4cab1cf38907c302f6b3b7a0a3ffd73f11
validationSha256: 79320eb3e0ddcd1088705e58bad0cce9eae0bed77bb948be031a247140005d10
---

# Spec: paper-scenes

size: standard
build-type: feature
release: timemachine/ui/
release: tools/
release: docs/
release: agents/
release: test/
Ungated: none
test-file: test/test_paper_scenes.py
test-file: test/test_paper_scenes_long.py
Close limit: expected to exceed; Close cites the validator's run (R5).
after-merge: H1
after-merge: H2
after-merge: H3
after-merge: H4

## 1. TLDR

- In the paper look the full-screen art shows all sixteen scenes of `papermoon/`, not only the rose. `program.py` decides which.
- The Controller says when, and with which song and second. One plain function, handed over by `app.py`, answers with a list of names in
  order of preference. The Scene on `ui-renderer` takes the first name it can show.
- The answer travels in one new field, `data`, on four requests, as in build 3 (GZ-D-058). No request is added.
- Scenes are made on `ui-prebuild`, one at a time, behind what a control needs. Until one is ready the present one stays.
- A change opens the record from the middle of the screen. A slow scene is left out; at the third the art goes off.
- `ui.json` takes old and new scene names in both looks. `art_pack.py sheet` draws the paper look.
- Today's look changes only in how it reads names. `papermoon/` does not change.
- Validation (`plans/paper-scenes/validation/`): `plan.json`, V1 (all of `test/`, planted pass), V2 (scope, planted pass), after-merge H1 to H4.

## 2. Terms

- **Part of a song**: `elapsed // 180`, counted from 0. Unknown position is second 0, so part 0.
- **Choice**: one `anim.Art` (4.1): names in order of preference for a moment of a show. **Pick**: the name the Scene takes from it.
- **Step**: a new choice while the art is on: a new song, or a part boundary reached by playing.
- **Shown**: the scene on the screen. From the first picture of a change on, that is the new one.
- **Target**: the picked scene that is not shown yet. **Next**: the pick for the next song, made ahead.
- **Out**: left out by the guard, for all shows until the next start. **Failed**: could not be made or drawn, for this show only.
- **Cover, under, Night, Front, Scene, Part, Job**: as in `plans/paper-lists/spec.md`.

## 3. Delta

**Added**

- `timemachine/ui/paper_art.py`: `Chooser` (4.2) and the stops of the drive (4.7). Loaded only in the paper look.
- `test/test_paper_scenes.py`, `test/test_paper_scenes_long.py`.

**Modified**

- `timemachine/ui/anim.py`: class `Art`; the field `data` on `Spin`, `Landing`, `Opening`, `Ambient`.
- `timemachine/ui/states.py`: the keyword `art_for`; the choice and its steps (4.3).
- `timemachine/ui/paper.py`: `Job`, `_bloom`, `ArtPart`, `Scene`, `FlightPart._ask`, `PlayingPart._want`, `Front` (4.4 to 4.6).
- `timemachine/ui/app.py`: builds the `Chooser`; `on_slow_scene`; venues for the drive in `_idle`.
- `timemachine/ui/scenes.py`, `timemachine/ui/settings.py`: scene names (4.8). `viz.py` needs no change.
- `tools/art_pack.py`: `sheet` (4.9).
- `test/test_paper_stage.py`, `test/test_art_packs.py`: only the tests of 4.10. No test of `test/test_paper_lists.py` changes.
- `docs/UI.md`, `docs/ARCHITECTURE.md`, `docs/CONTEXT.md`, `docs/CODEMAP.md`, `agents/IMPLEMENTATION.md`: 4.10.

**Removed**: nothing.

**The brief's facts, corrected from the code**

| Brief | Code |
| --- | --- |
| "No other older test changes" and ruling 12 | Two tests in `test_art_packs.py` check pixels of today's sheet through the default call. Both cannot hold (B1) |
| The seed is the one of the show's `Night` | `Night.seed` differs between a snowy show and the same show with no snow, and the weather is read from the venue (4.2) |
| Scenes other than poured paint and Band art take less than 0.5 s on the box | `COSTS.md` gives the drive and the sea about 1.1 s. All box numbers are estimates; H1 measures |
| V1 and V2 find their starting point from git | V2 does. V1's base count is a written number, to be measured |
| At most two made scenes beside the one shown | `COSTS.md` counts one. The brief wins; at most about 45 MB more |
| `settings._checked_field` (:93) | The function is at :83, its scenes branch at :93 |

## 4. Contracts

### 4.1 The choice (`anim.py`)

```
@dataclass(frozen=True)
class Art:
    step: int            # rises with every step and every opening; the Scene changes scene only when it does
    part: tuple          # (song number, part of the song) it was made for
    names: tuple         # names to try, best first
    spare: tuple = ()    # names to try when all of `names` are out or failed
    then: tuple = ()     # `names` for the next song at second 0; () on the last song
```

- `Spin`, `Landing`, `Opening` and `Ambient` get, as their last field, `data: object = field(default=None, compare=False, repr=False)`.
- `Opening` needs it because `_Poster` swallows the `Ambient` that follows it. Before the art opens the choice comes with `Landing` and `Spin`.
- `data` is None in today's look, and whenever the art is off by the switch or by the guard. `anim.py` gives it no meaning.
- A request without `data` leaves the Scene with its last choice for this show. With none, it is `Art(0, (0, 0), ("rose",))`: the older
  tests post requests by hand and go on seeing the rose.

### 4.2 Who chooses (`paper_art.Chooser`)

`Chooser(settings, artists, venue_of)`; `app.py` hands it to the Controller as `art_for`, in the paper branch only, beside `warm_for`.
`artists` is a call that gives `App._snap.artists`. It draws nothing and reads no file.

`chooser(view, titles, elapsed, step) -> Art`, on `ui-app`:

- **Order.** `program.order(code, seed, own, art=settings.art)`, once for a show (code, date), then kept. `own` is the owner's `scenes`.
- **Seed.** `Night(paper.view_of(view)).seed`, read once when the show's first choice is made. A `Night` takes 0.5 ms on the Mac. The seed
  is then kept, so a venue that arrives later cannot change the order in the middle of a show. The `Night` is not kept.
- **Want.** `program.scene_for(order, n, N, title, elapsed, code, None, own_cues)`. The title is cleaned with `text.clean_track`; a song with no
  title in `titles` gives "".
- **Names.** `[want]`, then the order after `want`, round to the name before it. A want outside the order (cue, deep list) is followed by the
  whole order. The first name that is not shown is then what `scene_for(..., shown)` gives (R4).
- **Spare.** The band's own order, made without the owner's list; `()` when the owner has none.
- **Then.** The same for song n + 1 at second 0.
- **Owner's cues.** A word with no a-z or 0-9 is left out, because `program.cue` would match it wrongly. With `art: false`, rows whose scene
  `program.known` reads as `art` are left out, so the package's own rows still apply.

`states.py` and `anim.py` import nothing of `papermoon` or `paper*`.

### 4.3 When (`states.py`)

- `Controller(..., art_for=None)`. With None nothing below runs. Today's `_pick_scene`, `_ask_step`, `_melt`, `_poll_want` run in both looks as
  they do now, so both looks post the same requests with the same `step` and `scene`; the paper Scene ignores those two.
- **Art closed.** The choice is made again when the song or the part of the song differs from the last one's `part`. Paused, stopped or
  loading: the last choice of this show stays; with none it is made at second 0.
- **Opening.** Always a new choice, at the seconds of now.
- **Art open, or open under a cover.** The Controller keeps the song, the part and the last position with its clock.
  - Another song: a new choice at second 0.
  - A higher part, reached by playing: a new choice. Reached by playing means that the position moved as far as the clock did, within 5 s.
  - Any other move of the position is a seek: the part is noted, no choice is made. The next boundary played through is the next step.
  - Unknown position: nothing is noted and no choice is made. When it is known again, that counts as a seek.
- After a cover the same rule applies to the time under it; coming back is not an opening.
- **No extra post.** A new song posts as today. A choice that changes alone goes with the next `Spin` or `Ambient`. If the view has not moved, the
  change of `data` counts as a move of the bar: posted within 1 s.

### 4.4 What is made, and in which order (`paper.Scene`)

**Pick.** The first of `names` that is not out, not failed and not shown; then the same in `spare`. None: the present scene stays; with none shown,
Playing stays.

- While the art is on, a pick is made only when `step` changes, or when the shown scene goes out or the target fails.
- The Scene keeps the last pick with its `part`. An opening with the same show and `part` takes that pick again. So closing and opening in
  one part of a song gives the same scene, also where "never twice in a row" had moved it on.

**Making.** `_bloom(name, view, stops)` runs on `ui-prebuild`. It makes a `Night` of its own from the view of that song, then `program.make`,
then the picture at `ART_FROM` (6.0). It returns (scene, picture). Its own `Night`, because the one on stage changes in place while it plays, some
scenes keep reading it (the shirt reads the song number), and a kept scene would keep a stage alive. The job's `kind` is the scene's name.

**What is asked for.**

| The screen | Asked for |
| --- | --- |
| Playing, not paused | the pick for an opening now, behind the Dial, where the rose is asked for today |
| Art on, a target is missing | the target |
| Art on, no target missing, no change running | the pick of `then` for the next song |
| A flight, also one kept under a cover, or another show's stage awaited | nothing |
| Art off by the switch, or three scenes out | nothing |

- In Playing, a wish that replaces another waits until it has stood 1.2 s (`AHEAD`). The first one of a show does not wait. While the art is on
  a target is asked for at once.
- At most one scene job that is not cancelled is in the Builder. A wish that has been replaced is cancelled. If it has begun, the next job is queued when it has
  ended, else at once. The Scene cancels first and then looks whether the job has begun; `Job.build` notes the beginning first and then looks at `cancelled`,
  and makes nothing if it is set. So neither can miss the other.
- `Job.build` drops its result when it was cancelled meanwhile. `Job.cancel` itself drops nothing: the Dial made ahead is read after it.
- **Kept.** The shown scene and at most two more, by (name, song number): the target or the pick for an opening, and the next song's. Others
  are let go. They stay over a drop, a pause and a closing; another show lets all go. A made scene is never made twice while it is kept.
- **A drop** cancels a scene job that has not finished, as today, also one that has begun: that one ends and its result is dropped. The next
  screen that wants the scene asks for it again.

**Controls first.** A scene job has a mark of its own, **put off**, apart from `cancelled`. It only keeps a job from beginning.

- **Set** by a stage (`FlightPart._ask`, `PlayingPart._want`) and a postmark (`Front.hold`): the control's job is queued first, then the scene job is marked.
  Set also when a flight part comes on (`_to_flight`, `_to_landing`), where no job is queued yet. A mark is never taken back.
- **Read** once, at the start of `Job.build`. Marked: it returns with nothing made, and the Builder ends the job as it ends any other. Not marked: it notes that
  the job has begun, and from there on the mark says nothing: the job runs to its end and its result is kept. `prebuild.py` does not change.
  `Job.missing` does not read the mark: the builders of the older tests end a job only after `build`.
- **Not made** is a scene job that is `finished` and has not begun, whatever its mark says. If its scene is still wanted, the Scene asks for it again with a new
  job, without a new wait of 1.2 s; during a flight only after the landing. The control's job was queued before the mark was set, so the new job is behind it.
- **Never twice, never lost.** For a put-off job the Scene asks again only after `finished`, so it never has to guess whether that job has begun. A put-off job whose wish is
  replaced, or whose show is left, is cancelled like any other.
- `Front.hold` runs on `ui-app`: one read of the Scene's job and one plain write, as `release` does today. The Scene sets its reference to a new job before it
  queues it, so a scene job that is ahead of the postmark is always the one that `hold` sees.

**Names that stay**, because older tests outside 4.10 use them:

| Name | What it means now |
| --- | --- |
| `Scene.rose_for(night)` | (scene, its picture at 6.0) of the pick for the show of `night` when it is made, else None; asks for it if nothing has. It works on a Scene that has had no message |
| `Scene.rose_failed` | True when no name of the choice is left to pick |
| `ArtPart.rose` | the shown scene; None until the first is on. `run.watch` is this object |
| job kind `rose` | the kind is the scene's bare name, so without `data` it is `rose`; the Dial's stays `dial` |
| `_bloom`, `_first_dial`, `_made_stage`, `_prepared` | the makers; looked up in the module when the job runs, and called with positional arguments only |
| `ArtPart._old`, `_reached`, `opens`, `since`, `closing`, `under` | as now; after a change they are those of the new scene, `since` its first picture |
| `Job(kind, make)`, `FlightPart._job`, `_asked`, `PlayingPart._wanted[0]`, `Front._mark[0]` | as now |

`Scene._rose_job` and `paper.Rose` are used only by helpers and tests of 4.10, so they may go. `ArtPart._first`, `_from`, `_back`, `_of`, `_song`, `_named`, `Scene._dial_job`,
`make_ahead`, `_ask_rose` and `_drop_rose` are in no test. All other names of `paper.py` stay.

### 4.5 Opening, changing, closing (`paper.ArtPart`)

- **Opening**: from the moon, as now, with the picked scene.
- **Change**: when the target is made. `record.through(night, old, first, p, 80, 64, 8, turn)` with `motion.opening`, over `motion.OPEN`. `old` is the last
  art picture without a song name, `first` the new scene's picture at 6.0. Both stand still. Then the scene runs on from 6.0.
- The new scene is `shown` from the first picture of the change. During it `moving` is True and `watch` is None. A step that comes during a change is
  picked at once and shown when the change has ended.
- **Name**: rises only for a new song, at once, over whatever is on, also when the scene comes later. Never at a 3-minute step.
- **Closing** in the middle of an opening or a change: from the picture on the screen, by the record, to the moon, as now.
- **Covers.** A cover over a change ends it: the new scene is there, open, when the cover goes. A scene that became ready under the cover is there,
  open, too. One still being made comes later, from the middle. None raises a name.
- **Failures.** Making or first picture fails: failed for this show, one log line of the Builder, the next pick is asked for. A later picture that raises: the same
  mark, then raised as today. With nothing left, Playing or the present scene stays and `moving` is False.

### 4.6 The guard

- `render.py` and its limit do not change. `run.watch` is the shown scene; None while it changes and once it is out.
- In the paper look `App.on_slow_scene` calls `Front.slow(fps)` first, on `ui-renderer`. It puts the shown scene's name out, writes one log line and
  says whether three are out. Only then is today's message queued, so `Controller.on_slow_scene` turns the art off as today.
- The log line comes from the logger of `paper.py`, starts with `paper: ` like its others, and gives the scene's name and the pictures a second:
  `paper: sea left out, 9.8 a second`. It never holds ` late, `, because H4 finds it by the first and sorts out the minute lines by the second.
- The next pick comes from the middle when it is made. Until then the slow scene stays. A call for a scene that is already out counts nothing.
- `Scene.visuals` stays the call it is; the three are a check of their own.

### 4.7 The drive

- Stops: this show, then the next seven dates of the same band in `App._snap.artists`. Each is `((m, d, y), venue)`.
- `App._venue_of` knows a venue by date, not by band. A date whose first band is another counts as unknown.
- A date with no known venue is left out, unless it is this show. Dates are walked in order; the seven are counted before leaving out.
- The stops are read when the drive is made, on `ui-prebuild`, by plain reads of dicts. Nothing is waited for.
- **Asking.** When "drive" is in the order, or a title of the show gives it as a cue, the chooser publishes the seven dates as one tuple.
  `App._idle` (on `ui-player`) asks for one of them with `_ask` when the show plays and `work` is empty. Each date is asked for at most once a
  show, whatever came of it. Another show replaces the tuple.

### 4.8 Scene names (ruling 3, GZ-D-054)

- `scenes.PAPER_ONLY`: `rose`, `art`, `dish`, `drive`, `sea`, `works`, `feathers`, `rays`, `donuts`, `bounce`. A test holds it equal to `program.SCENES` less
  `scenes.SCENES`, so neither module imports the other, and `settings.py` still does not name the package.
- `settings`: `scenes` and `cues` accept names of either table. A name in neither drops the field, as today.
- `scenes.band_scenes`: names of `PAPER_ONLY` are skipped; none left gives the table entry of the band. Other names go on unchecked, as today.
- `scenes.cue_for`: a row whose scene is in `PAPER_ONLY` is skipped.
- `settings.bands` keeps what the owner wrote. Nothing is translated or written back.

| Name in `ui.json` | Today's look | Paper look |
| --- | --- | --- |
| `swirl`, `plasma`, `roses`, ... (old only) | itself | what `program.OLD` says |
| `tiedye`, `liquid`, `kaleido`, `tunnel`, `scope`, `scales` (both) | today's scene | the new scene |
| the ten of `PAPER_ONLY` | skipped | itself |
| in neither table | the field is dropped | the field is dropped |

### 4.9 `tools/art_pack.py sheet`

- `sheet(root, out, look="paper")`; on the command line `--look now|paper`. `now` is today's sheet, byte for byte.
- Paper: for each band a row with Band art and the bouncing icon, drawn by `papermoon` at the scene's second 6.0.
- Packs come from `root`, then the built-in ones. `gallery.band_art` passes `artpack.pack_for` its own folders, so the tool puts a wrapper in its place
  for the time of the drawing. The wrapper swaps the home folder for `root`. It is put back in a `finally`.
- The tool does not read the runner's `ui.json`. `add`, `check` and `push` do not change.

### 4.10 Older tests and docs

Only the lines that became false change. Each is listed in REPORT.md with its old and new claim.

| Test | New claim |
| --- | --- |
| `test_art_packs.py`: `test_r12_sheet_first_tile_is_the_stencil_over_its_scene`, `test_r12_sheet_band_without_a_pack_is_one_row_of_bare_scenes` | the call gets `--look now`; every claim stays word for word (B1) |
| `test_paper_stage.py`: helpers `open_rose`, `rose_on`, `rose_on_panel` | they draw the scene that is shown |
| `test_r20_closing_for_another_show_keeps_the_rose_until_that_stage_is_made` | the scene is made by `program`, not `paper.Rose` |
| `test_r20_each_control_closes_the_rose_in_the_next_round_and_does_its_work` | any scene closes |
| `test_r20_the_rose_opens_after_the_delay_and_not_before_and_never_with_visuals_off` | a scene is asked for with visuals on, none with them off |
| `test_r20_with_no_rose_to_show_playing_goes_on_on_the_panel` | holds when every scene fails or is late |
| `test_r20_a_rose_too_slow_is_turned_off_by_the_guard_and_playing_stays` | the third slow scene turns the art off |
| `test_r20_none_of_todays_scenes_is_made` | the shown scene is one of `papermoon`; none of today's is made |

A test of this table that passes unedited is not edited. Every other test of these files, and all of `test_paper_lists.py`, passes unedited, among them the same
requests in both looks, the exact list of makers and the limit on living Nights.

Docs:

- `docs/UI.md`: "Adding a scene" (the rule of OV-36: a picture depends only on the show and `t`; poured paint excepted), "Overrides" (4.8), "Art packs" (4.9), "The
  paper look" (4.1 to 4.7 in short; what it says of the rose alone goes), the table of modules (`paper_art.py`).
- `docs/ARCHITECTURE.md`, `docs/CONTEXT.md`: where they say the paper look has one scene, or the guard turns off at the first.
- `docs/CODEMAP.md`: `paper_art.py`, the two new test files, the counts beside their folders, and what it says of `paper.py` where that goes stale.
- Decisions: GZ-D-054 (scene names), GZ-D-062 (who chooses, and how it travels), GZ-D-063 (jobs behind controls, scenes kept), GZ-D-064 (three slow
  scenes). D numbers from D-652, after a new `grep`.

## 5. Requirements

Each is proven by tests named `test_r<n>_...` in `test/test_paper_scenes.py`; R24 in `test/test_paper_scenes_long.py`. Fake clock, no network, `HOME` in a folder of its
own. The panel is read after `Stepped(push.PaperRenderer, 90)`. "From Controller to panel" means through `App`'s wiring, with no request built by hand.

**Which scene**

- **R1 Today's look (all rulings).** Without `art_for` every request has `data` None and equals today's. `paper_art` is not loaded. Older tests pass unedited but for 4.10,
  and all pictures of `test/reference/ui/` are the same. *Also V1.*
- **R2 The choice travels.** `data` is out of comparison and print on all four requests. The scene of an `Opening` is known without the `Ambient` after it. Both
  looks post the same sequence. A choice that changes alone is posted within 1 s.
- **R3 One order for a show (ruling 1).** The order equals `program.order` with the seed of the show's `Night`. A venue that arrives later, also one that turns snow on or off,
  changes nothing in this show. The same show again gives the same order.
- **R4 The rules of `scene_for`.** For all shown scenes, songs and seconds of a sample of shows, the first of `names` that is not shown equals `scene_for(..., shown)`. Covered:
  last song, each row of `CUES`, whole words only, the owner's rows first, deep list from 540 s, never the same twice in a row, a show of one song, an unnamed song.
- **R5 Steps (ruling 1).** While the art is on, 180 s of playing in one song is a step; 180 s of the clock with the position standing still is not. A new song is a step at
  once and starts at second 0. The boundary counts from the start of the song, not from the opening.
- **R6 Seek.** A seek forward or back, over one boundary or several, keeps the scene. The next boundary played through changes it.
- **R7 Unknown position (ruling 2).** No deep list and no 3-minute step, for as long as it is unknown. A stream that drops out and returns raises no step.
- **R8 Same scene again.** Close and open in one part of a song: the same scene, not made again; also after "never twice in a row" moved it on, and with a venue that
  arrived in between.

**Making**

- **R9 Made ahead (ruling 4).** In Playing the job behind the Dial is the scene an opening shows. With the art open and nothing missing it is the next song's. On the last
  song nothing is made ahead. A step to another scene asks for that one, and the present scene stays until it is ready.
- **R10 Only what is needed.** Ten songs skipped in 5 s, in Playing: at most two scene jobs begin. With the art on: at most one begins for each one that ended. In both cases the last
  wish is made and shown. A cancelled job leaves no result.
- **R11 Kept (ruling 4).** Never more than the shown scene and two others, through 30 songs, steps, closings and covers. Another show lets all go. A drop and a pause let no
  made scene go. A drop cancels one that is not made yet, and it is asked for again when it is wanted.
- **R12 Controls first (ruling 5).** With a scene waiting in the Builder, a landing's stage and a postmark are built before it, and the scene comes afterwards, once. No scene
  begins between the start of a flight and its landing, also with the same show, in the first 0.45 s, and with the flight under a cover. A control that comes just before, just after
  and in the middle of the beginning of a scene job: the scene is made once, its result is kept, and the wish is not lost.
- **R13 Threads.** Every scene is made on `ui-prebuild`. No pack is opened or fitted, no scene is made and no lock is waited for on `ui-renderer`. `ui-app` draws nothing.
- **R14 Failure.** Each of: making raises, the first picture raises, a later picture raises, all scenes fail. The scene is passed over for this show and tried again in the next show.
  The present scene or Playing stays. No tight loop: one try for a scene and a show.

**On the screen**

- **R15 All sixteen (ruling 6).** Each scene, from Controller to panel, is what `papermoon` draws for the same show, song and second: the first, a middle and a late picture. The opening's
  pictures equal `record.through` from the moon.
- **R16 The change.** From the middle (80, 64, r 8), with two still pictures, over `motion.OPEN`. No melt. The strips `art-open`, `art-next` and `art-close` hold with their own scenes.
- **R17 The name.** Rises once for a new song, at once, also when its scene comes later or not at all. Not at a 3-minute step, after a cover or at an opening.
- **R18 Closing.** Every control, in an opening, in a change (early, late) and when open: the first picture of the closing is the picture on the screen, and the control does
  its work as today.
- **R19 Covers.** Menu, message and volume over a scene, over a change and over a scene still being made; closed before and after it is ready: as 4.5. A song that
  changed under the menu: the present scene is back at once, the new one comes from the middle, with no name.
- **R20 The same picture.** Fifteen scenes give the same picture for the same show and `t`, whatever was drawn before. `liquid` is excepted.
- **R21 Art off (ruling 11).** By the switch, before and during a show, and after three slow scenes: no scene is made. Switched on again: one is.

**Guard, drive, names, packs**

- **R22 A slow scene (ruling 10).** One and two slow scenes: each goes out for all shows, the next comes from the middle, the art stays on. Three: the art is off as today. The guard
  reports none during a change. An owner's list whose only scene is out goes on with `spare`. Each scene that goes out writes exactly one log line, which starts with `paper: `, names
  the scene and does not hold ` late, `.
- **R23 The drive (ruling 9).** Stops for: the last show of a band, a band with one show, venues missing, a venue that comes late, two nights in one hall, a date shared with another band.
  Venues are asked for one at a time, only with an empty queue and a playing show, and only when the drive can come. A failed read is not asked again and does not hold up the next.
- **R24 Memory.** 2,000 pictures of each of the sixteen scenes: what is held after 2,000 is at most 1 MB more than after 1,000. In `test_paper_scenes_long.py`.
- **R25 Names in settings (ruling 3).** Old, new, mixed and unknown names, in `scenes` and `cues`, in both looks: as the table in 4.8. `PAPER_ONLY` is right. The file holds the
  owner's names after a save.
- **R26 Packs (ruling 7).** From Controller to panel: the owner's pack before the built-in one, `replace`, a broken file, a file over the limits, no pack.
- **R27 `art: false` (ruling 8).** Band art never comes: not from the order, from an owner's list with `art`, `roses` or `flash`, nor from an owner's cue. The icon still uses the pack.
- **R28 The sheet (ruling 12).** Both looks. Other art in the home folder does not show in either. `--look now` equals today's sheet. After an error `pack_for` and the preview are as before.

**The rest**

- **R29 Docs.** The table of requests in `docs/UI.md` equals the code; the sections and decisions of 4.10 are there; `docs/CODEMAP.md` names the three new files.
- **R30 Untouched.** `ui/papermoon/`, `ui/overlay.py`, `ui/art/`, `ui/viz.py`, `ui/render.py`, `test/reference/` as they are. Of the older tests only those of 4.10 change. *Proven by V2.*
- **R31 Time.** `test/test_paper_scenes.py` alone takes at most 60 s. `test/test_paper_scenes_long.py` is a file of its own for that reason and takes at most 90 s. *Proven by V1.*

## 6. Human checks (after the merge)

As the brief's table and text, on unit 1 (`tm1.local`) only: H1 speed, H2 your art, H3 Gizz colors, H4 a night. REPORT.md and the pinned plan hold the commands and the way back to
`stable`. REPORT.md names a song and a show for Band art and for the icon, read from `Chooser` with the packs of the repo.

**Threats.** Art packs are untrusted files. They keep the limits and the reader they have, and are read only on `ui-prebuild`. Scene names are checked against two fixed tables, and
cue words are compared as text. Titles and venues are only drawn. Log lines name a scene and a number. Nothing new is stored or sent: venues come from the lists on the box.

**Risk.** A scene costs more on the box than estimated. Then the guard leaves it out, H1 shows it before `stable` moves, and `tools/ui_look.py now` brings today's look back.

## 7. Out of scope (each absent from the diff)

- Any change under `ui/papermoon/`, `ui/overlay.py`, `ui/art/`, `ui/viz.py`, `ui/render.py`, `ui/push.py`, `ui/prebuild.py`, `test/reference/`, `plans/paper-engine/`.
- Any older test but those of 4.10. Any change of today's scenes, steps, melts or delays.
- Band artwork in the repo. New controls, menu rows or settings. A migration of `ui.json`.
- The gift box and its menu (build 5).

## 8. Defaults taken

The brief asks for no questions. Each of these is the way that changes less; the approval card lists them.

- **B1** `sheet` draws the paper look by default (ruling 12), so two older tests in `test_art_packs.py` get `--look now` in their call. Their claims stay word for word.
- **B2** The 2,000 pictures of each scene go into a second new test file. On the Mac they alone take about 45 s, and the first file may take 60 s in all.
- **B3** The order of a show is dealt once, at its first choice, and kept. Snow that becomes known with a later venue does not deal it again.
- **B4** A slow scene stays on the screen until the next one is made. Going back to Playing would be a move that nobody asked for.
- **B5** When every scene of the owner's list is out or has failed, the band's normal list goes on. With a list of one good scene, that scene simply stays.
- **B6** After a seek the next step comes at the next boundary that is played through.
- **B7** Coming back from a menu is not an opening: the scene that was on is back, also after a song change under the menu.
- **B8** The name of a new song rises at once, even if its scene comes later. The two belong to the song, not to each other.
- **B9** In Playing, a changed wish waits 1.2 s before it is made, so quick skipping makes nothing for the songs passed over.
- **B10** A date that two bands share has a venue only for the first of them; for the other the drive leaves it out. A venue per band would need a new read.
- **B11** An owner's cue word with no letter a-z or digit (such as one in Cyrillic) is ignored in the paper look, because the package reads only those. Today's look still matches it.
- **B12** The drive does not change once it is made; a venue that comes later is on it in the next drive that is made.
- **B13** Today's own choice of a scene goes on being worked out in the paper look and is ignored there, so both looks post the same requests.
