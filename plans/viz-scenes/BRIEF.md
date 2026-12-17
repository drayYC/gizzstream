# Brief: viz-scenes

size: standard
build-type: feature
prompt-token-budget: 120M

## Why

Visualizer pass 2, build 1 of 2. Vesper (the UI designer) delivered a second pass on the moving
art on Dec 16: 19 new or rebuilt scenes, color rules, era palettes, a better rule for which scene
plays next, and custom looks for the owner's five bands (Grateful Dead, King Gizzard, Phish,
Billy Strings, Widespread Panic). The owner reviewed it, benched every scene on unit 1 (all hold
19.5 to 20 fps) and adopted all of Vesper's rulings on Dec 16.

This build lands the scenes, the colors, the eras, the home-scene and next-scene rules, and the
part of the band art that scenes draw themselves (the two wallpaper scenes and the `dvd` icon),
so every band's scene list and record art are final after this build and change only once.
Build 2 (`art-packs`) adds the stencil and parade overlay, the owner tools and the art docs.

The owner's rule for this pass: **smooth beats fancy.** Every scene must hold 20 fps on unit 1.

## The design package (source of truth)

`plans/viz-scenes/design/` (the owner copies it in before the build; see Owner setup). Read
`SPEC-VIZ.md` first. Where the spec and the reference code disagree, the reference code wins for
pixels and the spec wins for behaviour (as GZ-D-025 did for pass 1).

- `SPEC-VIZ.md`: the spec (revision B, addendum 1). This build is its **sections 1 to 6, 7.4
  (reading packs only) and the wallpaper and icon parts of 7.2**, plus the code map in section 8.
- `gizz_viz2.py`: the 19 scenes, palette styles (OKLab), `BAND_SCENES2`, `GENERAL2`, `DEEP`,
  `BAND_DEEP`, `NOT_HOME`, `show_scenes2`, `make_scene2`, `BAND_PALETTES2`, `ERAS`, `band_look`,
  `era_palette`, `CUES`, `cue_for`, `next_scene`. It runs on the shipped engine and edits nothing.
- `gizz_art.py`: pack reading and conversion (`read_manifest`, `find_pack`, `convert_stencil`,
  `convert_sprite`, `Pack`, `pack_for`, `icon_mask`) are this build. `Overlay`,
  `ambient_picture`, `add`, `check`, `sheet`, `bench` are build 2: leave them out.
- `art/`: the built-in pack (5 bands, 22 original drawings, 203 KB). Never band logos.
- `frames/*-strip.png`, `frames/eras.png`, `frames/records.png`, `frames/palettes.png`: reference
  pictures for this build. `frames/band-*.png` show the overlay too: build 2's references.
- `render_viz2.py`, `bench_viz2.py`: how the references and the bench were made.
- `make_art.py`: draws `art/` with cairocffi. Reference only: never run, never imported by tests.

## Facts about the repo (rechecked 2026-12-17 at main = 0ded49c, after this-day PR 14; stable is still d34bd05)

A line number that has moved is a fact to correct, not a stop.

- **Scenes.** `timemachine/ui/scenes.py`: nine classes, `SCENES` (`:298`), `GENERAL` (`:299`),
  `BAND_SCENES` (`:302`), `band_scenes()` (`:314`, override > table > GENERAL).
- **Engine.** `timemachine/ui/viz.py`: `Scene.__init__(self, sd, colors, geom=None)` (`:179`),
  `show_scenes()` (`:194`, home = `seed(collection, *date, "scene") % len`),
  `make_scene(name, collection, date, colors, track=0, geom=None)` (`:204`), `texture()` (`:234`),
  `Palette.smooth/bands/glow` (`:109-128`), `to_panel` (`:272`), `fog` (`:289`).
- **Colors.** `timemachine/ui/theme.py`: `BANDS` (`:78`, name, accent, palette, years), `NEUTRAL`
  (`:129`), `band()` (`:175`, override fields win), `AMBER` (`:19`).
- **Who reads a show's colors.** `records.art()` (`ui/records.py:18`) passes
  `theme.band(collection)[2]` to `viz.texture`; its cache key is `(collection, date, scene)`.
  `screens.scene_for()` (`ui/screens.py:245`) passes `band(s.collection)[2]` to `make_scene`
  and picks `names[step % len(names)]` unless given `name`.
- **Ambient flow.** `ui/states.py`: `_open_ambient` (`:998`) sets `_amb_step = 0`;
  `_step_ambient` (`:1013`) adds 1 on each track change or every `AMBIENT_STEP = 180.0` s (`:44`);
  the controller posts `Ambient(view, self._amb_step, caption)` (`:789`, `:1005`, `:1011`).
  `ui/anim.py`: `Ambient` (`:659`, fields `show, step, caption`; another `step` melts over
  `MELT_FRAMES = 20`), `_live()` (`:552`, key `(collection, date, step)`, makes the scene with
  `warmed_scene()` (`:542`) when the request starts: the first `frame()` runs on the render
  thread), Opening pre-builds frames 14-21 from the step-0 scene (`ui/prebuild.py:204`).
- **Seconds into the track.** `states.on_position(pos, dur, read_at, track)` (`:341`) keeps
  `self._pos` and `self._read_at` from the player's `progress()` on the jack and on Sonos
  (`sonos.py` `progress` `:550`, via `ui/adapters.py:258`). So `next_scene` can get elapsed
  seconds on both outputs.
- **Track titles.** `timemachine/showdata.py` cleans titles (best-tape); `ui/text.py` re-exports
  `clean_track` (`showdata.py:381`), which `screens.py` uses.
- **Settings.** `ui/settings.py`: `BAND_FIELDS = ("name", "accent", "palette", "scenes", "years")`
  (`:23`), `validate_bands` (`:80`) drops a bad field whole; `scenes` names are checked against
  `scenes.SCENES` (`:70-73`).
- **Packaging.** `setup.py` `package_data` (`:61`) lists every data file by name (fonts,
  metadata). The box runs an editable install (`~/tm-env`, `pip install -e .`), so data files
  load from the checkout there; a wheel install needs them listed.
- **Updater and `~/.gizzstream/`.** `timemachine/updater.py` changes only the checkout
  (`git checkout`, never `git clean`, `:368`, `:560-569`) and its own files in `~/.gizzstream`
  (`update.json`, the journal, `healthy`, `rolled-back`). A folder `~/.gizzstream/art/` survives
  Update and rollback untouched.
- **References.** `test/reference/ui/` holds the screen references; `tools/render_screens.py`
  renders, compares (pixel-exact) and `--update-references NAME ...` rewrites them.
  Samples: `test/ui_samples.py` (Dead 5/8/1977, Gizz 9/14/2024, Phish 12/31/1995, Panic
  4/18/1998, Osees 6/2/2019).
- **Bench.** `tools/pi_bench.py` loops over `SCENES`, so new scenes are timed with no change.
- **Unit 1 bench of this package (Dec 16, owner):** every scene 19.5 to 20.0 fps; draw 0.8 to
  4.1 ms (scope, strings, infinity about 4 ms; milk 3.3 ms); full push 10.4 ms; ambient picture
  4.7 ms. Worst frames are first-frame warm-ups: scope and strings 146 ms, infinity 127, milk 115,
  fuse 29, fire 23 (the shipped `trails` is 134 ms the same way).
- Decisions so far: GZ-D up to GZ-D-029 (GZ-D-028 this-day, merged; GZ-D-029 show-end, PR 15,
  still open). Build series D up to D-544 (show-end). Continue from D-545.
- **Open build that overlaps (show-end, PR 15, draft).** It changes `ui/states.py`
  (`on_position` and the code around `:317-390`, `:566`, `:1550`) and `ui/app.py` (`_receive`),
  and will likely merge to `main` before this build does. Read `self._pos` and `self._read_at`;
  do not edit `on_position` or `App._receive`, so the two branches merge cleanly. Do not take any
  of show-end's changes into this branch.

## Rulings (settled; not memo choices)

1. **Vesper's rulings are adopted** (owner, Dec 16) with these IDs: VZ-1 = GZ-D-030, VZ-2 =
   GZ-D-031, VZ-3 = GZ-D-032, VZ-4 = GZ-D-033, VZ-5 = GZ-D-034, VZ-6 = GZ-D-035, VZ-7 = GZ-D-036,
   VZ-8 = GZ-D-037, VZ-9 = GZ-D-038, VZ-10 = GZ-D-039, VZ-11 = GZ-D-040, VZ-12 = GZ-D-041,
   VZ-13 = GZ-D-042. This build implements GZ-D-030 to 036, 039, 041, 042, and the `eras` and
   `cues` fields of 040. Build 2 does 037's stencil and parade, 038, and 040's `art` key.
2. **Scenes (GZ-D-030).** All 19 classes go into `ui/scenes.py`, ported from `gizz_viz2.py`.
   The nine shipped classes are not edited: their pixels must not change. Helpers shared by the
   new scenes (`_Drift`, `_Glow`, `_Points`, `_Roto`, `_Wallpaper`) go there too. Every new scene
   keeps the scene rules in `docs/UI.md` "Adding a scene".
3. **Lists (GZ-D-031).** `GENERAL` and `BAND_SCENES` become `GENERAL2` and `BAND_SCENES2` merged
   over the shipped table (Dead & Co, JRAD, DSO keep their lists name for name). Add `DEEP`,
   `BAND_DEEP`, `NOT_HOME`.
4. **Color (GZ-D-032).** The OKLab functions and palette styles (`flow`, `flats`, `heat`, `glow`,
   `tints`, `two_layer`) go into `ui/viz.py` beside the shipped `Palette` methods, which stay as
   they are. `theme.BANDS`: Billy Strings accent `242,84,48` and palette
   `214,44,40 / 236,176,44 / 40,130,112 / 22,16,20`; Widespread Panic accent `255,104,40` and
   palette `255,150,30 / 204,62,28 / 250,225,180 / 6,44,54` (owner approved both, Dec 16). These
   are the only changes the normal screens show.
5. **Eras (GZ-D-033).** `theme.ERAS` as in `gizz_viz2.py`. One function,
   `theme.show_colors(collection, date, overrides=None)` (the reference's `era_palette`): an
   override `palette` wins, else the override `eras`, else `ERAS`, else the band palette; a date
   with no year (mini records, `(0, 0, 0)`) uses the band palette. `records.art` and
   `screens.scene_for` both use it (the record and the ambient scene must agree, or Opening
   shows a jump). Accents never change by era.
6. **Home scene (GZ-D-034).** `viz.show_scenes` takes the reference `show_scenes2` rule: the home
   scene is drawn only from scenes not in `NOT_HOME`. A list with no `NOT_HOME` scene gives the
   shipped result name for name (Dead & Co, JRAD, DSO records unchanged).
7. **Next scene (GZ-D-035).**
   - `scenes.next_scene(names, step, n, N, title, elapsed_s, collection, cues)` as in the
     reference, with `title` the cleaned title and `elapsed_s` the seconds into the current
     track: `self._pos` plus the time since `self._read_at` while playing; 0 when the position is
     unknown (then the deep-list rule simply never fires).
   - The controller picks the name and posts it: `Ambient` gains a `scene` field (the name);
     the renderer makes the scene by that name (`scene_for(show, step, name=...)`), and a new
     `step` still means "melt". Step 0 is always the home scene, so Opening and its pre-built
     frames are unchanged.
   - When `next_scene` names the scene already on screen at a 3-minute melt, take the next name
     on the list instead, so a melt always changes the picture.
   - A band adds cue words with `cues` in `ui.json` (a list of `[[words...], scene]` pairs, put
     before the built-in ones).
8. **No hitch at a melt.** A new ambient scene's first `frame()` (up to 146 ms on unit 1) must
   not run on the render thread. Make and warm the incoming scene off the render thread (the
   `ui-prebuild` builder or a thread like it); the outgoing scene keeps running until it is
   ready, then the 20-frame melt starts. Opening keeps its own warmed step-0 scene as today.
9. **Band knows itself (GZ-D-042).** `Scene.__init__(self, sd, colors, geom=None, collection="")`
   and `viz.make_scene` passes `collection`. No shipped scene reads it. `dvd`, `roses` and
   `flash` do.
10. **Packs, read only (GZ-D-036, GZ-D-039).** New `timemachine/ui/artpack.py` from the first
    part of `gizz_art.py` (pack format 1, section 7.4): find, read, check and convert a pack;
    lookup per band = the owner's folder `~/.gizzstream/art/<Collection>/` first, then the
    built-in `timemachine/ui/art/<Collection>/` after it, unless the owner's `pack.json` says
    `"replace": true`. Converted once on first use and kept in memory; never written. One log
    line per problem; a bad entry is dropped, the rest stays. The built-in `art/` goes to
    `timemachine/ui/art/` and is listed in `setup.py` `package_data` (PNG and `pack.json`).
    The repo never ships a band's logo, mascot or album art: only Vesper's original drawings.
11. **Wallpapers and icon (part of GZ-D-037).** `roses` and `flash` draw the band's sprites
    (owner's first, then built-in; `"wallpaper": false` opts a sprite out). `dvd` bounces the
    pack's `icon`, else its first stencil, else a small record. No stencil or parade overlay in
    this build.
12. **Speed (GZ-D-041).** No heavy effect, no new pre-built frames. Every scene's `frame()` on
    the Mac must stay within 2x the reference's time (bench in the tests, generous margin).
13. **When auto mode denies a step,** follow Mason's rule as written (a denied scripted file
    change is made once with Edit or Write and reported; any other denial is final: stop and
    report). Never try a denied step a third way. Note each one under `## Mason friction`.

No other behaviour changes. Layouts, menus, input, renderer tiers, Travel, Landing, Closing and
the slow-scene guard are untouched.

## Owner setup before the build

On the Mac, once (copies Vesper's package into the repo, without the review media):

```
mkdir -p ~/dev/gizzstream/plans/viz-scenes/design && rsync -a --exclude review/ ~/Downloads/gizzstream-viz2/ ~/dev/gizzstream/plans/viz-scenes/design/
```

Nothing on the box. Nothing by hand on git (`start.sh` returns to `main`). Quit Docker and other
heavy apps before validation.

## Work (paths the build may touch)

release: timemachine/ui/
release: plans/viz-scenes/design/
release: setup.py
release: tools/pi_bench.py
release: tools/render_screens.py
release: docs/
release: README.md
release: agents/IMPLEMENTATION.md
release: test/
Ungated: none
test-file: test/test_viz_scenes.py

Limits on the shared files:
- `plans/viz-scenes/design/`: committed as delivered (no `review/`). Not edited.
- `ui/states.py`, `ui/anim.py`, `ui/app.py`, `ui/prebuild.py`: only the scene name in
  `Ambient`, `next_scene` and its inputs, and the off-thread warm-up of ruling 8.
- `setup.py`: `package_data` for `ui/art/` only.
- `tools/pi_bench.py`: only if a new scene needs it (it already loops over `SCENES`).
- `test/reference/ui/`: rewrite only references that change because of rulings 4 to 6, and list
  them in REPORT.md.
- `docs/UI.md`: Bands (new palettes, eras, `eras` and `cues` overrides), Adding a scene (palette
  styles, `NOT_HOME`, the `collection` argument), the scene table. The "Art packs" section is
  build 2's.

## Validation

- **Close limit.** The suite ran past 190 s at best-tape and grows here, so:
  `Close limit: expected to exceed; Close cites the validator's run (R5).`
- **After-merge checks:** none. Every human check runs on the build branch.
- **Agent-run:** pytest over `test/` with the existing harness, read from JUnit XML. It passes
  only if `test/test_viz_scenes.py` ran and nothing failed (planted pass). No network, fake
  clock. Cover at least:
  - each of the 19 ported scenes gives the same `uint8` frame as the reference class in
    `plans/viz-scenes/design/gizz_viz2.py` (imported from there) at t = 0, 2, 4, 8, 16, 32 s,
    at full screen and `Geom.square(200)`, for at least two bands' colors; and matches
    `frames/<name>-strip.png` (panel-converted) within a mean absolute difference under 2/255;
  - the nine shipped scenes give byte-identical frames to `main` (pin a hash per scene);
  - scene rules: no float array made in `frame()` (allocation check as the shipped tests do),
    any `Geom`, same picture for the same seed;
  - lists: Dead & Co, JRAD, DSO unchanged; the five bands as in `BAND_SCENES2`; home scene never
    in `NOT_HOME`; a list with no `NOT_HOME` scene gives the shipped home;
  - `theme.show_colors`: each era boundary year, a date with no year, an override `palette`
    winning over `eras`, override `eras` winning over `ERAS`; record art and the step-0 scene use
    the same colors; `frames/eras.png` and `frames/records.png` reproduced within tolerance;
  - accents: Billy and Panic as in ruling 4; every band accent at least 40 degrees of OKLCH hue
    from AMBER (Vesper's measure in `frames/palettes.png`: Panic 41, Billy 48, others 43 or more);
  - `next_scene`: the four rules in order, each cue row, whole-word matching (`rosebud` is not
    `rose`), `cues` from `ui.json` first, the last track coming home, the deep list from 540 s,
    no repeat at a 3-minute melt, unknown position = no deep list;
  - the controller posts the chosen name; the renderer melts on a new step; the incoming scene's
    first frame never runs on the render thread (fake slow scene, 150 ms first frame: no render
    frame longer than one tick while it warms);
  - packs: owner first then built-in, `replace`, a bad entry dropped with one log line, a missing
    folder fine, file and size limits, converted once (second call does no I/O); wallpapers use
    owner sprites when present; `dvd` icon order (icon, first stencil, record);
  - `setup.py` lists every file under `timemachine/ui/art/`;
  - `settings.validate_bands` accepts good `eras` and `cues`, drops bad ones whole;
  - frame time per new scene on the Mac within 2x the reference.
- **Owner-run (human) checks** on unit 1 (Wi-Fi "This One", Sonos room "Office"), on the build
  branch. Deploy (no installer re-run: no service change):
  `cd ~/gizzstream && git fetch origin && git checkout --detach origin/build/viz-scenes && ~/tm-env/bin/pip install -e . -q && ~/tm-env/bin/python -c 'import json,os;p=os.path.expanduser("~/.timemachine_options.txt");d=json.load(open(p));d["UPDATE_BRANCH"]="build/viz-scenes";json.dump(d,open(p,"w"),indent=1)' && sync && sudo systemctl restart timemachine`
  Use Menu > Restart, never pull the power. This branch does not have show-end's jack fix (PR 15):
  if the box freezes at the end of a show, `sudo systemctl restart timemachine` gets it going. Record each check in the build session
  (`record viz-scenes Hn pass|fail`) or from a Terminal tab.

  | Check | sudo over SSH | At the box | Ethernet unplugged | Phone |
  | --- | --- | --- | --- | --- |
  | H1 | yes | yes | no | no |
  | H2 | no | yes | no | no |
  | H3 | no | yes | no | no |
  | H4 | yes (copy art) | yes | no | no |

  - **H1 (speed):** `sudo systemctl stop timemachine`, then
    `cd ~/gizzstream && ~/tm-env/bin/python tools/pi_bench.py --screen`, then
    `sudo systemctl start timemachine`. Pass: every scene 19.5 fps or better. Paste the last block.
  - **H2 (the look):** play 5/8/1977 (Dead): the record and, after 45 s idle, the ambient scene
    are a tie-dye-family look in the 1972 red/white/blue era. Skip to a track with a cue word
    (for example a `Dark Star` or `Scarlet Begonias` on a Dead date of your choice): the melt
    goes to `stars` or `roses`. No visible stutter at any melt. Billy Strings and Widespread
    Panic Playing screens show the new accents.
  - **H3 (eras and records):** play a Gizz 2017 show and a Gizz 2022 show: the records and
    ambient colors differ by era. A Dead & Co show looks exactly as before.
  - **H4 (your art, read only):** copy your converted art to the box:
    `rsync -av ~/Desktop/gizzcast_images/gizz-art/ drayensor@timemachine1.local:.gizzstream/art/`,
    then Menu > Restart. On a Dead show in ambient, wait for `roses` (or skip tracks): the
    wallpaper shows your images among the built-in roses. `dvd` bounces your icon. Then Menu >
    Update: the art folder is still there afterwards (`ls ~/.gizzstream/art`).
  - A check recorded fail is either waived (`waive viz-scenes Hn <reason>`) or fixed and
    re-recorded before the merge. Merge (merge commit) only when Close's last line says
    `pr: <url> ready`. Then `git push origin origin/main:stable`, and set `UPDATE_BRANCH` back
    to `stable`, `git checkout --detach origin/stable`, `sync`.

## Brief's list (answer each in REPORT.md, in this order)

1. The 19 scenes: file and class names, and any place the port differs from the reference.
2. Frame times on the Mac, reference vs port, per new scene.
3. Which reference screens changed (names) and why (record, accent, era).
4. How the controller works out `elapsed_s`, and how `next_scene` reaches the renderer.
5. How the incoming scene is warmed off the render thread, and the longest render frame seen in
   the test with a 150 ms first frame.
6. The pack lookup order, the limits, and what a bad pack logs.
7. Pi commands to deploy, to return to `stable`, and the H1 bench command.
