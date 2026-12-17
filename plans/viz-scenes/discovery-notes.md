# Discovery notes: viz-scenes (index)

Four discoverer dispatches, one per area, saved verbatim:
- `discovery-notes-scenes.md`: scenes.py, viz.py, theme.py, records.py, the reference classes and tables.
- `discovery-notes-ambient.md`: states.py, anim.py, prebuild.py, render.py, app.py; the warm-up and next_scene inputs.
- `discovery-notes-packs.md`: gizz_art.py, the pack format, settings.py, setup.py, updater.py.
- `discovery-notes-tests.md`: test suite, references, tools, validation conventions, docs.

The recommendations in those files are the discoverers', not rulings. The brief's rulings win.

## Brief claims checked (merged)

Holds: every line number in the brief's Facts for scenes, engine, colors, record and screen colors, ambient flow, seconds, titles, settings, packaging, updater; the samples; pi_bench looping over SCENES; the art folder (checked by the orchestrator: 27 files, 207,612 bytes = 203 KB, largest PNG 43 KB, every PNG within 1024 px, every sprite strip divides by its `frames`).

Differs:
1. The warm `frame(0.0)` runs in `Ambient.start()` -> `_live` -> `warmed_scene`, on the render thread (the brief's point stands).
2. `render_screens.py` and the reference tests compare within a tolerance (mean < 2, fewer than 10 pixels off by more than 24); only the tool's "UPDATED" diff is exact. With no names, `--update-references` rewrites failing references only. The tool always exits 0.
3. Show-end changes `adapters.py` and `menus.py` too, plus docs, IMPLEMENTATION.md and shared test files (see below).
4. GZ-D-029 and D-542 to D-544 exist only on `origin/build/show-end` (checked there). On main the last is GZ-D-028. Continuing at GZ-D-030 and D-545 is right.

A requirement rests on this one, and the two sources read differently:
5. Rulings 9 and 11 (and VZ-13, SPEC 475) say `roses` and `flash` read the collection and draw "the band's sprites". In the reference code each has a fixed band: `Roses.collection = "GratefulDead"`, `Flash.collection = "BillyStrings"` (gizz_viz2.py ~:1330-1342), whatever show is playing. SPEC :112-113 lists them under those two bands. The difference shows only when a title cue (`rose`, `scarlet`, ...) sends ANOTHER band's show to `roses`, or an owner `scenes`/`cues` override does: the reference then shows Dead roses, a literal reading shows that band's sprites (Gizz: gators), and a band with no pack gets a sheet of dots only.

## Reference code against the rulings

- `cue_for` uses `cues or CUES`: passed cues REPLACE the table. Ruling 7 says owner cues go BEFORE the built-in ones.
- The last-track and cue rules apply while `elapsed_s < 180`. Deep index is `int(elapsed_s // 180) % len(deep)`.
- The reference has no "no repeat at a 3-minute melt" rule; ruling 7 adds it.
- If every name is in NOT_HOME, the home rule falls back to the whole list.
- `icon_mask` is uncached, logs nothing and ignores `replace`; `_packs` is keyed without palette.

## Show-end (PR 15) diff, read by the orchestrator

`timemachine/` changes: `adapters.py` (bounded waits, `play()` returns a bool, `at_end`), `app.py` (`_late`, `_settle`, `_receive` track branch, `_do_play`, `_do_seek`, `_do_save`, `_idle`), `menus.py` (`thisday_rows`), `states.py` (`on_playing`, `on_position`, `on_track`, new `on_player_idle`, `_reset_play`, the switch result). It does not touch `adapters.progress`, `states.__init__`, `_post_play`, `_step_ambient`, `_post_ambient` or `_open_ambient`. Likely merge friction: `docs/ARCHITECTURE.md`, `docs/UI.md`, `agents/IMPLEMENTATION.md`, `test/ui_samples.py`, `test/ui_fakes.py`, `test/test_ui_app.py`, `test/test_ui_menus.py`, `test/test_this_day.py`. Keep edits there small and away from its hunks. After the jack's end the index can read -1 on both branches: guard `n`.

## Cross-area traps for the architect

- Shown and wanted step/scene must be separate in the controller: `_post_play` reposts Ambient about once a second, so raising `_amb_step` before the warm scene is ready puts the hitch back on the render thread.
- `Ambient.scene` needs a default so that a step-0 post still equals `Opening.after` (`_Poster` drops the duplicate by equality, app.py:75).
- An unknown scene name makes `start()` fail on every repost. Names from `next_scene`, `DEEP`, `BAND_DEEP` and owner `cues` must be in `SCENES`.
- `_shown_pos` returns a stale value when the position is unknown. Ruling 7 wants 0 then. On the jack, position and index are two reads, so at a track change the position can belong to the old track.
- Sonos: `Tape.titles` comes from the full `tape.tracks()` (app.py:665), but the room's queue drops tracks with no web file (`sonos.show_urls` :275-304), such as set-break silence, and `playlist-pos` is the queue slot. So on a Sonos show with breaks, `n` and the title can be off by the breaks already passed and `n == N` may never be true. Screens have this today; fixing it is outside this build (app.py and sonos.py limits). State it as a known limit.
- Travel's tunnel goes through `scene_for(show, name="tunnel")` (anim.py:408). Era colors in `scene_for` would reach Travel, which the brief calls untouched, while ruling 5 says `scene_for` uses `show_colors`. Settle it in the spec.
- Importing the reference in tests: `GENERAL2` doubles once the port lands, `register()` mutates the shipped tables, `_Wallpaper.collection` is shadowed by the base class's new attribute, `Dvd` reads `_context`, `gizz_art` must be importable, and HOME must be an empty temp folder or the Mac's own art changes the pixels.
- Strips are stateful: copy `render_viz2.run()`'s exact call order (0.25 s steps, the first call of each interval repeated).
- `DecompressionBombError` derives from `Exception` only (checked), and `"size": 1e999` or `"stencils": 5` raise errors the reference does not catch. A hand-edited pack must not break a scene.
- `package_data` must stay a literal list: two tests read it with `ast.literal_eval`.
- `scenes.py` has an import-order test: nothing may be read, drawn or decoded at import, in `artpack.py` too.
- Tests broken by design are listed in the ambient and tests files. Pin or extend them; remove none. `test_pi_bench_math_only` has a 60 s limit and will run 28 scenes.
- `plans/viz-scenes/design/` is a release path and must be committed: the tests import from it.
