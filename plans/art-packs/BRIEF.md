# Brief: art-packs

size: standard
build-type: feature
prompt-token-budget: 100M

## Why

Visualizer pass 2, build 2 of 2. Build 1 (`viz-scenes`, PR 16) landed Vesper's 19 new scenes, the
era colors, the next-scene rule, and the part of the band art that scenes draw themselves: pack
reading (`ui/artpack.py`), the built-in drawings, the two wallpaper scenes and the `dvd` icon.

This build adds the rest of the band art: the **stencil** (the band's mark, filled with the running
scene in shifted colors) and the **parade** (a row of small pictures crossing the screen), the
80-second overlay clock that times them, the `art` switch in `ui.json`, and the owner's tool
`tools/art_pack.py` (`add`, `check`, `sheet`, `push`) that turns any picture into pack files on the
Mac and puts them on a box. The owner has his own band images ready on the Mac. The gift unit's Dead
look (his Steal Your Face over `tiedye`) is the picture this pass is built around.

The owner's rule for this pass: **smooth beats fancy.** Every scene must still hold 20 fps on unit 1.

## The design package (source of truth)

`plans/viz-scenes/design/` (already on `main`, committed by build 1; nothing to copy in). Read
`SPEC-VIZ.md` sections 7 and 8 first, and `ART-SHOPPING-LIST.md` for how the owner uses the tool.
Where the spec and the reference code disagree, the reference code wins for pixels and the spec
wins for behaviour (as GZ-D-025 did for pass 1).

- This build is `SPEC-VIZ.md` **7.2 (stencil and parade), 7.3, 7.4 (`add`, `check`, `sheet`),
  7.5 (`push`, the `art` key)** and the `screens` and `anim` rows of section 8.
- `gizz_art.py`: `SHIFT`, `GLOW`, `BARE`, `CYCLE`, `STENCIL_IN/OUT`, `FADE`, `PARADE_IN/OUT`,
  `LEVELS`, `Overlay`, `ambient_picture`, `_cut_background`, `_to_stencil`, `add`, `_packs_in`,
  `check`, `sheet`, `bench` are this build. Its reading and conversion half is already in
  `timemachine/ui/artpack.py` (build 1, with D-590, D-591, D-613, D-614 and RB6 differences): use
  that, never a second reader.
- `bench_viz2.py`: the overlay and first-frame lines go into `tools/pi_bench.py`.
- `frames/band-*.png`: the five reference pictures for this build (scenes, then stencil and parade
  frames from the built-in art; made by `render_viz2.py` `band_sheets`).
- `make_art.py`, `render_viz2.py`: reference only. Never run, never imported by tests.

## Facts about the repo (rechecked 2026-12-17 at main = 4949735, after show-end PR 15 and viz-scenes PR 16)

A line number that has moved is a fact to correct, not a stop. `scenes.SCENES` has 28 names.
A small separate fix build for the wallpaper seam (`scenes._Wallpaper` dots at tile edges) may land
first; this build does not edit `scenes.py`, so the two do not overlap.

- **Pack reading (build 1).** `timemachine/ui/artpack.py`: `pack_for(collection, roots=None)`
  (`:65`, converted once per band and kept, under one lock), `wallpaper_motifs` (`:82`), `icon_mask`
  (`:92`), `_key` (`:110`: default roots are `~/.gizzstream/art` then `BUILTIN_ROOT`), `_note`
  (`:123`, one log line per problem per process, band + entry + fixed reason, no path), `_build`
  (`:311`). A stencil is `{"mask": (128, 160) uint8, "scenes", "file"}`; a sprite carries its entry's
  settings plus `"images"` (RGBA frames), `"w"`, `"h"`. There are **no fade tables** (D-574: left for
  this build). Limits: `MAX_FILE` 300 KB, `MAX_SIDE` 1024, `MAX_ITEMS` 8, `SPRITE_MAX_H` 48,
  `SPRITE_MAX_W` 120. First conversion of the largest allowed pack took about 0.55 s on the Mac
  (D-615); expect several times that on the Pi.
- **Scenes that use packs.** `ui/scenes.py`: `_Wallpaper` uses `artpack.wallpaper_motifs` (`:1312`),
  `Flash` (`:1349`), `Roses` (`:1356`), `Dvd` (`:1365`, `artpack.icon_mask` `:1382`). `NOT_HOME`
  (`:1547`). These three are `BARE`: they take no overlay.
- **Drawing an ambient frame.** `ui/screens.py`: `scene_for(s, step=0, name=None)` (`:246`, step 0
  uses `track` 0 so it equals the record), `scene_frame(sc, t)` (`:262`, index image ->
  `viz.smooth_rgb` -> `viz.fog` -> RGB), `ambient(s, t, sc=None, title=0.0)` (`:268`: scene frame,
  then the caption box from `top - 16` to y 124, then the 3 px progress line). `travel` (`:418`) also
  calls `scene_frame`; it must not get an overlay.
- **The live scene and its clock.** `ui/anim.py`: `_Live` (`:524`, `t` = seconds since the scene came
  on screen, never back, at most `SCENE_LEAP` = 1.0 s a frame), `warmed_scene(show, step, name)`
  (`:542`), `_live(shared, show, step, scene, warm)` (`:553`, key `(collection, date, step)`, kept in
  `shared[HOME]`; the replaced one goes to `shared[OLD]` for the melt), `_AmbientRun` (`:634`,
  `_caption(i)` gives the caption's opacity; `frame` (`:651`) calls `screens.ambient` for the live
  scene and, during a melt, for the old one), `Ambient` (`:666`, fields `show, step, caption, scene,
  warm`), `CAPTION_IN` 6 / `CAPTION_HOLD` 120 frames (`:76-77`). Closing takes the last picture shown
  from `shared[PICTURE]` (`:60`).
- **Warming off the render thread.** `ui/prebuild.py`: `SceneWarm` (`:217`) makes a melt's next scene
  on `ui-prebuild` via `anim.warmed_scene`; Opening's pre-built frames 14-21 use
  `screens.ambient(show, 0.0, scene)` (`:214`). Opening and the pre-build draw the scene at t = 0.
- **Settings.** `ui/settings.py`: `SETTING_KEYS` (`:28`), `Settings` dataclass (`:32`), `load`
  (`:157`), `apply(settings)` (`:191`, hands band overrides to `theme`), `save` (`:220`, writes only
  keys that are new or changed). `app.main` loads and applies at start (`ui/app.py:1210-1211`).
- **Screen references.** `test/ui_samples.py` draws S20a at t = 4, S20b at t = 6, S20c at t = 5 and
  Closing from t = 3: all before the overlay's first second (10 s), so **no reference changes**.
- **Bench.** `tools/pi_bench.py`: `run_math` (`:66`), `math_lines` (`:100`, the first lines of the
  paste-back block), `main` (`:173`). Unit 1, Dec 16: ambient picture 4.7 to 5.0 ms with the overlay;
  stencil and sprites well under 1 ms (`bench_viz2.py`).
- **Packaging.** `setup.py` `package_data` (`:61`) already lists `ui/art/` (build 1). `tools/` is
  not packaged.
- **Owner's Mac.** Repo `~/dev/gizzstream`, Python `~/.venvs/gizzstream/bin/python` (docs/UI.md
  "Timing the engine"). His converted art (pack format 1, five band folders) is in
  `~/Desktop/gizzcast_images/gizz-art/`; it is already on unit 1 in `~/.gizzstream/art/` (viz-scenes
  H4). macOS blocks Desktop and Downloads over SSH, so any command that reads them runs in Terminal
  on the Mac.
- **Updater and `~/.gizzstream/`.** The updater touches only the checkout and its own files
  (`update.json`, journal, `healthy`, `rolled-back`), never `~/.gizzstream/art/` or `ui.json`.
- Decisions so far: GZ-D up to GZ-D-042 (GZ-D-029 show-end, 030-042 viz-scenes, all merged). Build series D
  up to D-625 (viz-scenes). Continue from D-626.

## Rulings (settled; not memo choices)

1. **What this build implements.** GZ-D-037's stencil and parade, GZ-D-038 (the overlay clock) and
   the `art` key of GZ-D-040. Everything else in GZ-D-030 to 042 is built and stays as it is.
2. **Where the code goes.** A new module `timemachine/ui/overlay.py` holds the tables (`SHIFT`,
   `GLOW`, `BARE`), the clock constants and `Overlay`, ported from `gizz_art.py`. It takes a Pack
   from `artpack.pack_for`. The fade tables (`mask * k // LEVELS`, k = 0..8, uint8) are made once per
   stencil and kept with the band's pack, not per frame and not per visit. `artpack.py` keeps its
   reading role; add to it only what `check` and `sheet` need (see 7).
3. **Where it draws.** `screens.scene_frame(sc, t, overlay=None)`: `overlay.index(idx, t)` on the
   index image before `smooth_rgb`, `overlay.paint(im, t)` on the RGB picture after `fog`, both before
   the caption and the bar (the order of `gizz_art.ambient_picture`). `screens.ambient` passes an
   overlay through. Only Ambient draws one: Opening, its pre-built frames, Travel, Landing and Closing's
   own drawing never do (Closing may start from a last ambient picture that holds one; that is fine).
4. **The clock (GZ-D-038).** The overlay's `t` is the live scene's own clock (`_Live.t`), so it starts
   at 0 when the scene comes on screen and repeats every 80 s: nothing 0-10 s, stencil develops
   10-12, holds to 38, dissolves 38-40, parade 44-78 (sped up if needed to be off screen by 78).
   Silent at t < 10, so Opening's hand-over and every screen reference are unchanged. A scene that runs
   on (no other scene to go to, D-603) keeps its clock and so its cycle.
5. **Made with the scene.** The overlay is made with the live scene, for the same key, and dropped with
   it (`_live`); the melt's outgoing scene keeps its own overlay for that second. Which stencil and
   sprite is fixed by collection, date, track, step and cycle (`viz.seed(..., "art", track, step)`),
   so the same show looks the same on every box. `track` is the scene's track (0 at step 0).
6. **Never on the render thread.** Converting a pack (up to a few seconds on the Pi) and making fade
   tables never run on the render thread. Warm the band's pack and its tables on `ui-prebuild` when a
   show is chosen (the same place its record art and Opening frames are pre-built) and with each
   `SceneWarm`. If the render thread makes an overlay and the pack is not ready, that visit gets no
   overlay (it never waits); a later visit picks the pack up. Test it with a fake pack that takes
   500 ms to convert: no render frame longer than one tick.
7. **Not under the caption, not over the bar.** While the caption's opacity is above 0, the overlay
   draws nothing (stencil and parade both). Stencils stay above y 118; sprites never below y 121 (as
   the reference clamps). `BARE` scenes (`dvd`, `roses`, `flash`) take none; `drip`, `stars`, `fuse`
   take no stencil, as in the reference tables.
8. **The `art` key (GZ-D-040).** `ui.json` gains a top-level `art`: a bool, default `true`, in
   `SETTING_KEYS` and `Settings`. A value that is not a bool gets the default with the existing log
   line. `false` turns stencils and parades off; wallpapers and the `dvd` icon still use the packs. It
   is read at start and applied like the band overrides (`settings.apply`). No menu row; the app never
   writes it unless the owner's file has it.
9. **`tools/art_pack.py`** (runs on the Mac from the repo root, `~/.venvs/gizzstream/bin/python
   tools/art_pack.py ...`; stdlib + Pillow + numpy + the repo, no network but `push`):
   - `add <root> <Collection> <image> [stencil|sprite] [<frames>] [dark]`: the reference `add`, as is.
     It writes only inside `<root>/<Collection>/`. A Collection name must be a plain folder name (the
     same rule as `artpack._key`). `<root>` is any folder, never assumed to be `~/.gizzstream/art`.
   - `check <root>`: per band, what each pack holds and every problem, using `artpack`'s own reader and
     its own fixed reasons (so the Mac and the box agree). Exit 0 when every pack is clean, else 1.
   - `sheet <root> <out.png>`: the reference sheet, drawn with the repo's scenes and `overlay.py`, with
     the packs, wallpapers and icon read from `<root>` only (never from `~/.gizzstream/art` on the Mac;
     add a preview root to `artpack` for this, tool-only, off by default, reset after).
   - `push <root> <user@host>`: runs `check` first and stops on exit 1. Refuses a root with no band
     folder holding a `pack.json`. Then `rsync -av --delete <root>/ <user@host>:.gizzstream/art/`
     (that folder only, never `.gizzstream/` itself, which holds `ui.json` and the updater's files),
     then `ssh <user@host> sudo -n systemctl restart timemachine`. If the restart is refused it prints
     one line telling the owner to use Menu > Restart, and exits 1. It prints each command before it
     runs it. `--dry-run` passes `-n` to rsync and skips the restart.
   - Plain-English help with the three-command flow of `ART-SHOPPING-LIST.md`.
10. **`tools/pi_bench.py`.** Adds to the paste-back block: first-frame ms per scene (as
    `bench_viz2.py`), `overlay ms: stencil= sprites=` and `ambient picture ms: plain= stencil=
    sprites=` (swirl, Grateful Dead 5/8/1977, the band's pack as the box has it), and
    `art packs: <bands> converted in <ms> ms, +<MB> MB` (the process's resident memory before and
    after converting the five bands' packs; `resource` or `/proc/self/status`, no new dependency).
11. **Repo art stays original.** The repo never ships a band's logo, mascot or album art: only Vesper's
    drawings in `timemachine/ui/art/`. Tests use those and images they draw themselves. The owner's
    folder is never read by tests and never committed.
12. **Speed (GZ-D-041).** No new pre-built frames, no float arrays per frame. On the Mac,
    `Overlay.index` + `paint` per frame within 2x the reference `Overlay` on the same inputs.
13. **When auto mode denies a step,** follow Mason's rule as written (a denied scripted file change is
    made once with Edit or Write and reported; any other denial is final: stop and report). Never try a
    denied step a third way. Note each one under `## Mason friction`.

No other behaviour changes. Scenes, lists, colors, eras, next-scene, layouts, menus, input, renderer
tiers, Travel, Landing, Opening, Closing and the slow-scene guard are untouched.

## Owner setup before the build

None. The design package is on `main` already. Quit Docker and other heavy apps before validation.

## Work (paths the build may touch)

release: timemachine/ui/
release: tools/art_pack.py
release: tools/pi_bench.py
release: docs/
release: README.md
release: agents/IMPLEMENTATION.md
release: test/
Ungated: none
test-file: test/test_art_packs.py

Limits on the shared files:
- `ui/scenes.py`, `ui/viz.py`, `ui/theme.py`, `ui/records.py`, `ui/states.py`, `ui/menus.py`: not
  edited, unless a fact above turns out wrong and the plan says why.
- `ui/artpack.py`: reading behaviour unchanged; additions for ruling 6 (warm), 7 (`check`'s problem
  list) and 9 (`sheet`'s preview root) only.
- `ui/anim.py`, `ui/prebuild.py`, `ui/app.py`: only making, warming and passing the overlay, and the
  caption rule.
- `test/reference/ui/`: no reference changes. If one changes, stop and report.
- `plans/viz-scenes/`: not edited.
- `docs/UI.md`: a new **"Art packs"** section (what a pack is, the two folders and their order,
  `pack.json` fields and limits, the four uses, the 80 s clock, `art`, the four commands with the
  owner's flow, that the repo ships only original drawings and an owner's images stay on their box);
  the bench lines in "Timing the engine"; `art` in "Settings". `docs/CODEMAP.md` and
  `docs/ARCHITECTURE.md` gain `overlay.py` and `tools/art_pack.py`.

## Validation

- **Close limit.** The suite ran past 190 s at viz-scenes (4613 tests) and grows here, so:
  `Close limit: expected to exceed; Close cites the validator's run (R5).`
- **After-merge checks:** none. Every human check runs on the build branch.
- **Agent-run:** pytest over `test/` with the existing harness, read from JUnit XML. It passes only if
  `test/test_art_packs.py` ran and nothing failed (planted pass). No network, no real `ssh` or
  `rsync` (a fake on `PATH` or an injected runner), fake clock. Cover at least:
  - `Overlay` gives the same `index` and `paint` output as the reference `Overlay` (imported from
    `plans/viz-scenes/design/gizz_art.py`) given the same converted pack, for every `SHIFT` and
    `GLOW` scene and a `BARE` one, at t = 0, 9.9, 10.5, 11, 20, 38.5, 39.9, 44, 60, 77.9, 80, 90.5,
    and with `hard` (`lino`); and the five `frames/band-*.png` reproduced within a mean absolute
    difference under 2/255;
  - the clock: silent before 10 s and between 40 and 44 s and after 78 s of each cycle; stencil
    levels rise 10-12 and fall 38-40; the parade is off screen by 78 s at the slowest speed;
    sprites never below y 121, stencils above y 118; the pick is the same for the same show, track,
    step and cycle, and differs by cycle;
  - nothing drawn while the caption shows; a melt keeps the old scene's overlay on the old scene;
  - only Ambient draws an overlay; Opening's pre-built frames and every screen reference are
    byte-identical to `main`;
  - ruling 6: pack conversion and fade tables never on the render thread; fake 500 ms pack: no render
    frame longer than one tick, that visit has no overlay, a later one does;
  - `art`: default true; `false` gives no stencil or parade while `roses`, `flash` and `dvd` still
    show pack art; a non-bool gets the default; `save` does not add `art` to a file without it;
  - `art_pack.py`: `add` on a plain-background, a clear-background, a checkerboard and a dark-line
    image the test draws (sprite, stencil, `icon`, `pack.json` entries as the reference writes them);
    `add` refuses a bad Collection name and writes nothing outside `<root>/<Collection>/`; `check`
    exit codes and its reasons equal `artpack`'s; `sheet` writes a PNG and reads only `<root>`;
    `push` runs check, stops on a bad pack and on a root with no packs, targets exactly
    `.gizzstream/art/`, uses `--delete` only there, `--dry-run` passes `-n` and skips the restart, a
    refused restart exits 1 with its one line;
  - `pi_bench.py` prints the new lines (math only, no screen);
  - overlay time per frame on the Mac within 2x the reference.
- **Owner-run (human) checks** on unit 1 (Wi-Fi "This One", Sonos room "Office"), on the build
  branch. Deploy (no installer re-run: no service change):
  `cd ~/gizzstream && git fetch origin && git checkout --detach origin/build/art-packs && ~/tm-env/bin/pip install -e . -q && ~/tm-env/bin/python -c 'import json,os;p=os.path.expanduser("~/.timemachine_options.txt");d=json.load(open(p));d["UPDATE_BRANCH"]="build/art-packs";json.dump(d,open(p,"w"),indent=1)' && sync && sudo systemctl restart timemachine`
  Use Menu > Restart, never pull the power. Record each check in the build session
  (`record art-packs Hn pass|fail`) or from a Terminal tab.

  | Check | sudo over SSH | At the box | Mac Terminal (not SSH) | Ethernet unplugged | Phone |
  | --- | --- | --- | --- | --- | --- |
  | H1 | yes | yes | no | no | no |
  | H2 | no | yes | no | no | no |
  | H3 | yes | yes | no | no | no |
  | H4 | yes (push) | yes | yes | no | no |

  - **H1 (speed and memory):** `sudo systemctl stop timemachine`, then
    `cd ~/gizzstream && ~/tm-env/bin/python tools/pi_bench.py --screen`, then
    `sudo systemctl start timemachine`. Pass: every scene 19.5 fps or better; ambient picture with
    stencil and with sprites 6 ms or less; the `art packs` line is there. Paste the last block.
  - **H2 (stencil and parade):** play 5/8/1977 (Dead) and leave it for ambient (45 s idle). About 10 s
    after the scene comes on, a mark (yours or a rose, bolt or turtle) fades in filled with the scene's
    shifted colors, holds, and fades out at about 40 s; from about 44 s a row of small pictures crosses
    near the bottom and is gone by about 78 s. Neither covers the progress line. No stutter at any
    point. (Any button closes ambient, so just watch.)
  - **H3 (`art` off):** stop the service first, so the app cannot save over the edit:
    `sudo systemctl stop timemachine && ~/tm-env/bin/python -c 'import json,os;p=os.path.expanduser("~/.gizzstream/ui.json");d=json.load(open(p)) if os.path.exists(p) else {};d["art"]=False;json.dump(d,open(p,"w"),indent=1)' && sync && sudo systemctl start timemachine`.
    In ambient for 80 s: no mark and no parade; the scenes run as before. Then the same line with
    `True`: they are back.
  - **H4 (the Mac tool, in Terminal on the Mac):**
    `cd ~/dev/gizzstream && ~/.venvs/gizzstream/bin/python tools/art_pack.py check ~/Desktop/gizzcast_images/gizz-art`
    (lists five bands, exit with no PROBLEM lines), then
    `~/.venvs/gizzstream/bin/python tools/art_pack.py sheet ~/Desktop/gizzcast_images/gizz-art ~/Desktop/sheet.png`
    and open it (your images over each band's scenes). Try `add` on a copy, not your folder:
    `cp -R ~/Desktop/gizzcast_images/gizz-art /tmp/art-try && ~/.venvs/gizzstream/bin/python tools/art_pack.py add /tmp/art-try GratefulDead <any picture>`
    (a sprite and a stencil are written). Then
    `~/.venvs/gizzstream/bin/python tools/art_pack.py push ~/Desktop/gizzcast_images/gizz-art drayensor@timemachine1.local`:
    it checks, syncs, restarts the box, and the box comes back with your art in ambient.
  - A check recorded fail is either waived (`waive art-packs Hn <reason>`) or fixed and re-recorded
    before the merge. Merge (merge commit) only when Close's last line says `pr: <url> ready`. Then
    `git push origin origin/main:stable`, and on the box set `UPDATE_BRANCH` back to `stable`,
    `git checkout --detach origin/stable`, `sync`.

## Brief's list (answer each in REPORT.md, in this order)

1. Where the overlay is made, warmed, kept and dropped, and which thread does each.
2. How the caption rule and the melt rule are done.
3. Overlay frame time on the Mac, reference vs port, per scene kind (shift, hard, glow, sprites);
   the longest render frame in the 500 ms pack test.
4. The `art` key: how it is read and applied, and what `false` leaves on.
5. `tools/art_pack.py`: each command, its exit codes, and exactly what `push` runs.
6. Any place the port differs from the reference, with the D number.
7. Pi commands to deploy, to return to `stable`, and the H1 bench command.
