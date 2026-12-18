# Discovery notes: art-packs (index)

Three mason:discoverer dispatches, read only, at main = 4949735. Each report is saved verbatim beside this file:

- `discovery-notes-design-ref.md`: gizz_art.py parts to port, artpack.py in full, D-590/591/613/614/RB6, SPEC-VIZ 7-8, frames/band-*.png, built-in art.
- `discovery-notes-render-path.md`: screens/anim/prebuild/app, the caption and melt, the warm thread, the tick test model, references.
- `discovery-notes-settings-tools.md`: settings.py, pi_bench.py, tools and their test patterns, the harness and the viz-scenes validation layout, docs and decision ids.

## Brief claims checked (merged)

Every line number and fact in "Facts about the repo" holds, except these:

1. **`push`'s restart command differs (a requirement rests on it).** Ruling 9 says `ssh <user@host> sudo -n systemctl restart timemachine`. The box's sudoers rule (`timemachine/bin/trixie/install_service.sh:52-53`) allows only `/usr/bin/systemctl restart timemachine.service` and `/usr/bin/systemctl restart --no-block timemachine.service`, matched exactly, so the short name is refused under `sudo -n` on a correctly installed box. `tools/ui_switch.py:21` already uses `sudo -n systemctl restart --no-block timemachine.service`. -> memo's first choice.
2. **"Warm when a show is chosen, the same place its record art and Opening frames are pre-built" names two places.** When a show is chosen, `App._warm` (`app.py:322-334`) queues only the Landing holder. Opening's frames and scene are queued later, through `pre_ahead("opening")` (`states.py:339`, `app.py:295`), once the show is playing. Facts difference; the pack warm can go in either or both.
3. `screens.travel` is defined at `:411`; its `scene_frame` call is at `:418` (the brief's line). Trivial.
4. `setup.py` lists `ui/art/` file by file (`:76-102`), not as a folder. This build adds no art files, so nothing changes.
5. `~/.gizzstream/` also holds `wifi-backup.json` (`timemachine/wifi/backup.py:17`) besides `ui.json` and the updater's files. This strengthens ruling 9's "that folder only".
6. Test count 4613 holds (viz-scenes run). The ">190 s" figure is not in a recorded file (the planted XML is an older 3639-test, 169 s run).

## Facts the spec needs (from the three reports)

- `artpack.pack_for` holds one module-wide `threading.Lock` for the whole conversion (`artpack.py:38`, `:65-79`). A render-thread call while `ui-prebuild` converts the same band would block, so ruling 6 needs a non-blocking "is it ready" check, not `pack_for`.
- artpack's stencil masks are uint8 read-only views. Fade tables need `mask.astype(uint16) * k // 8` (k = 0..8), or the multiply wraps. `Pack` has no slot for them, and its dicts are "do not modify".
- `_note` logs once per process (`_logged`) and stores nothing. `check` needs a recording hook that is not deduped, plus a fresh read (`clear()` or a new key). `pack_for` never decodes the icon, so `check` must call `icon_mask` to surface icon problems. Entries past 8 are dropped silently.
- Preview root: `_key` (`:116-117`) is the one place all default-root reads pass through (`pack_for`, `icon_mask`, `wallpaper_motifs`, so `_Wallpaper`/`Flash`/`Roses`/`Dvd` too). Open: preview as `(root,)` or `(root, BUILTIN_ROOT)` (the box's own order, and what the reference does).
- The caption: `screens.ambient` draws `scene_frame` (`:275`) before the caption branch (`title > 0`, `:277`), so ambient must withhold the overlay when `title > 0`. The melt's old scene is drawn with no title (`anim.py:660`).
- `_Live` (`anim.py:524`) carries the clock and goes to `shared[OLD]` for the melt, so an overlay kept on `_Live` follows both rules with no extra bookkeeping. `Opening.start` (`:625`) can make a `_Live` on the render thread.
- The sprite clamp is top `<= 122 - h`, so the bottom row is at most y 121. Stencils are pasted at `max(2, (118 - h)//2)`, size `<= 112`.
- `frames/band-*.png` row 1 is drawn with `viz.to_rgb` after `run()` steps (not this build's path); row 2 (7 tiles) is `ambient_picture` + `to_panel`, with `ov.stencils`/`ov.sprites` set by hand. The port should keep those as plain assignable lists.
- The 500 ms test has a model: `test_viz_scenes.py:3546-3615` (fake clock, real Renderer, `longest_fake <= tick`, thread names). The reference loader is `test_viz_scenes.py:88-134`, and the HOME fixture is `empty_home` at `:61-69`.
- `pi_bench`: two existing tests pin the paste-back block to two lines (`test_ui_engine.py:1574-1577`, `:1645-1646`) and must be updated. Imports stay inside `load_engine`. RSS: Linux `/proc/self/status` VmRSS; macOS has only `ru_maxrss` (a peak, in bytes).
- `push` test pattern: an injected `run` with `RunRecorder` (`test_ui_app.py:45-53`), as for `ui_switch`.
- Validation layout to copy: `plans/viz-scenes/validation/` (`plan.json`, the `v1-*-tests-pass.py` judge, `no_network.py`, `count_collected.py`, a planted-pass XML). `BASE_TESTS` becomes 4613.
- References compare by mean < 2/255 and < 10 pixels over 24, not byte for byte. Opening's built-vs-live frames are compared byte for byte (`test_ui_menus.py:2620-2644`).
