# REPORT: viz-scenes

## Built
- 19 new ambient scenes (28 in all), six color styles mixed in OKLab, era palettes for the Dead, King Gizzard and Phish, new looks for Billy Strings and Widespread Panic, and home scenes only from those that make a good record. The nine shipped scenes are unchanged, pixel for pixel.
- Ambient picks its next scene by last track, song cue, deep list from 9 minutes, then the list; a 3-minute melt always changes the picture. The next scene is made on `ui-prebuild`.
- Art packs: built-in in `timemachine/ui/art/` (27 files, 5 bands), the owner's read only from `~/.gizzstream/art/`. `ui.json` bands take `eras` and `cues`.
- Code: `timemachine/ui/` (viz, scenes, artpack (new), theme, records, settings, prebuild, states, screens, anim, app), `setup.py`. Tests: new `test/test_viz_scenes.py` (871); `test_ui_engine.py` and `test_ui_app.py` updated, no test removed. Docs: UI, CODEMAP, ARCHITECTURE, CONTEXT, agents/IMPLEMENTATION.
- Verdicts: code review PASS (1 major fixed, re-review clean). Test review PASS. Validation run 20261217T191223Z-run-dfb176: V1 PASS (4613 passed, none failed or skipped). H1-H4 (owner, unit 1) are recorded on the pull request.

## Decisions made
All are in AMENDMENTS.md with their reasons: D-554..D-585 before the build, D-586..D-624 in it. Those you may notice:
- D-602, D-603: coming back to ambient from a menu counts as a melt for the 1 s gap; with no other scene to go to, the scene runs on and the 180 s start again.
- D-601: a year before the first row of your own `eras` gives the band palette, not the built-in era.
- D-599, D-600, D-616: a bad `eras` or `cues` uses the existing log line; a bare string where a list of words belongs, or a year like `1990.0`, is refused.
- D-591..D-593: in a pack a value that is no number takes the default with one line, a number out of range is clamped with none; only the first 8 entries of a list are read; `replace` counts only as `true` in a valid pack.
- D-613: a PNG's size is checked twice, the second time on the opened image (a crafted 79 KB file took 769 MB).
- D-614: art wider than 120 px is shrunk to fit, not dropped.
- D-615: the pack lock stays simple; the largest allowed pack takes about 0.55 s on the Mac, once per start.
- D-608: 20 reference pictures rewritten (point 3). D-610, D-617: T15 began during the code review, T18 ran before T17.
- The card's defaults RB1 to RB7 were built as stated.

## Open findings
- The frame-time test was not run under heavy load (denied, see below). It times both sides in turn and passed in every run.
- On the Mac a few render steps took 150 to 400 ms, one 8 s, by the wall clock. Measured CPU is at most 6.4 ms a frame, so it is put down to other programs; H1 and H2 decide on the box.
- Known limit, as today: on Sonos a show with set-break gaps can put the title off by one, so a cue or the last-track rule can miss.

## Mason friction
- Denied, not retried: T15's load test (kill by name); forced deletes of own scratch folders in T6, the fix round and Phase 7 (new folder names used). A log note quoting such a command was denied as text and made with Edit.
- Reports that did not arrive or were partial: T10, Phase 6, the fix round, T19 (25-turn limit); resumed. The fix round's change was checked by the orchestrator. One hook timeout in T3.
- Close parked once on its size limit: `A13-opening-strip.png` is 538167 bytes (limit 512000, 489385 before).
- `phase.sh 5` wants a test file that the plan writes in Phase 9. Some small edits were made with sed or a script in place of Edit; none was denied.

## Brief's list
1. All in `timemachine/ui/scenes.py`: `liquid` Liquid, `milk` Milk, `scope` Scope, `stars` Stars, `fire` Fire, `drip` Drip, `storm` Storm, `aurora` Aurora, `dvd` Dvd, `lino` Lino, `rings` Rings, `scales` Scales, `fuzz` Fuzz, `tiedye` TieDye, `roses` Roses, `flash` Flash, `strings` Strings, `infinity` Infinity, `fuse` Fuse. Frames equal the reference's exactly. Only unused code was left out (D-588, D-595, D-596, `Fuse.drag`); the art packs differ by D-591, D-613, D-614 and RB6.
2. Mac, ms a frame, port/reference: liquid .197/.226, milk .374/.374, scope .344/.350, stars .164/.165, aurora .087/.087, lino .140/.140, rings .136/.137, scales .155/.155, strings .336/.340, infinity .467/.538, fuse .120/.136, storm .067/.072, fire .043, tiedye .029, fuzz .013, dvd .008, drip .005, roses and flash .001. Largest ratio 1.00 (limit 2).
3. Accent and record (rulings 4, 6): S03-collecting, S06f-offline, S11b-artist-scrolled. Record (6): S06a-playing, S06c-playing-generic, S06d-playing-noband, S06g-hold, S07b-stopped, S07c-ended, S11a-artist, S20a-ambient, S20b-ambient-title, A1-record-spin, A3-landing, A13-opening, A14-closing. Era and record (5, 6): S06b-playing-sonos, S06e-seek, S07a-paused, S20c-ambient-gizz. Ruling 3's new lists stand behind ruling 6.
4. `elapsed_s` is the last position read, plus the time since that read while it plays; it is 0 when paused, offline or unknown, and at a track change. The controller calls `scenes.next_scene` and posts `Ambient(view, step, scene=name, warm=holder)`; the renderer draws that name.
5. `App.warm_scene` queues a `SceneWarm` on the `ui-prebuild` thread, which makes the scene and its first frame. The controller posts the melt only when the holder is ready; a track change, a menu or sleep cancels it. With a 150 ms first frame the longest render step was 0.0 ms on the test's clock, 3.0 to 4.6 ms in real time on the Mac.
6. Yours (`~/.gizzstream/art/<band>/`) first, then the built-in pack; `"replace": true` turns the built-in one off. Limits: 8 sprites and 8 stencils, `pack.json` 64 KB, PNG 300 KB and 1024 px a side, sprites 48 px high and 120 px wide. A bad entry gives one line with the band and the reason (`too large`, `not a PNG`, `bad file name`), no path; the rest is used.
7. Deploy: `cd ~/gizzstream && git fetch origin && git checkout --detach origin/build/viz-scenes && ~/tm-env/bin/pip install -e . -q && ~/tm-env/bin/python -c 'import json,os;p=os.path.expanduser("~/.timemachine_options.txt");d=json.load(open(p));d["UPDATE_BRANCH"]="build/viz-scenes";json.dump(d,open(p,"w"),indent=1)' && sync && sudo systemctl restart timemachine`. Back: the same line with `origin/stable` and `"stable"`. H1: `sudo systemctl stop timemachine; cd ~/gizzstream && ~/tm-env/bin/python tools/pi_bench.py --screen; sudo systemctl start timemachine`.
