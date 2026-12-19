# Discovery notes: fix-pack (index)

Four mason:discoverer dispatches, one per area, run in parallel at main 0e3a267. Each report is saved verbatim:

- `discovery-notes-ui-dial.md`: items 2, 3, 4 (startup Dial, histogram, two bands, S24, reference harness)
- `discovery-notes-app-player.md`: items 1, 6 (jack jump, Sonos track list, boot restore)
- `discovery-notes-sonos-fseek.md`: item 7 (hold FFwd on Sonos)
- `discovery-notes-scenes.md`: item 5 (wallpaper dots)

## Brief claims checked (merged)

Most claims hold. Line numbers that moved by one or two are noted in the area files. The differences:

### Differences that a requirement rests on (memo's first choices)

1. **Wallpaper, ruling 5.** The strip comparison `test_r2_strip_matches_reference_picture` (limit 2.0) renders the design's own classes, not `scenes.py`, so the fix cannot move it (before = after). But there is a stricter test the brief does not name: `test_r1_parity_with_reference` (test/test_viz_scenes.py:151-161) asserts `np.array_equal` between our `roses`/`flash` frames and the design's `gizz_viz2` classes, which have the same cut-dot bug. After the fix the seam pixels differ, so the roses and flash cases fail (2 scenes x 2 bands x 2 geoms). The design must not be edited (ruling 5). This needs an owner ruling: how test_r1 treats roses/flash, or stop.
2. **Histogram colour, ruling 3.** `theme.NEUTRAL[0]` is `(255, 190, 40)`, exactly `theme.AMBER`. The ALL BANDS menu row passes the whole `NEUTRAL` list as a mini-record palette; there is no single "ALL BANDS accent". Bars in `NEUTRAL[0]` would hide the AMBER current-year bar. The other entries are `(244,244,236)`, `(96,96,120)`, `(18,18,26)`.

### Other differences (memo's `Facts from the brief check`)

- **Ruling 5 validation method.** "Compare the tile wrapped by half a tile with itself" fails even with a correct fix: the dot grid is not invariant under a half-tile shift. Use a dots-only tile (the art-pack "broken sprite" fixture) and check mirror symmetry at the seams and the dot-pixel count instead (scenes notes, section 5).
- **Cut dots are half dots** at x = 0 (even rows) and y = 0 (last row); no quarter dots in the code.
- **Boot restore (ruling 6).** The path does not exist: the new UI saves `TRACK_NUM` but never restores a show at boot (`adapters.SavedState`, `App._load`). Only `_do_switch` maps a track between outputs.
- **Sonos end and titles.** `Controller.on_ended` does not read `len(titles)` (the Sonos end is `("track", None)`); the readers are the jack end check in `on_player_idle`, the skip clamp `_target`, the view's N and title, and `_pick_scene` (song cues).
- **`_do_switch`** never updates the controller's titles; `on_switched` only replaces `room`. A controller-side change is needed (titles in the `switched` message).
- **Sonos seek errors** are already logged once at ERROR with `_describe` by `_command` (`Sonos fseek failed: ...`). The silent drops are the plain returns in `_fseek` (no show/ended/armed/reload, taken, window with another slot, unreadable position, last track).
- **`_window_open`** is at sonos.py:618, not :617.
- **Startup hold** must cover `loading` as well as `collecting` (a cached archive posts no collecting message). The Controller cannot tell "facts not read" from "no venue": it needs a `facts_known`-style seam, default open, so existing rigs keep opening the Dial at once. Two tests call `on_loaded` on a real App (`test_ui_app.py:622`, `test_best_tape_app.py:457`).
- **Per-band tape count** per date is not in `Snapshot`; `tapes[iso]` is the total. A defaulted Snapshot field is the least invasive.
- **Screen count tests.** `test_ui_screens.py` hard-codes 65 names; it becomes 68. `docs/CODEMAP.md` and `docs/UI.md` counts follow.
- **Two real two-band dates** for H3 were not found by discovery (needs the archive).

## Candidate causes, Sonos hold FFwd (ranked, not established)

1. Window drop: `_fseek` sends nothing while the room still reports the old slot after a skip (sonos.py:1102-1109), for up to ~4 s, with no log. Pinned by test_ui_app.py:1881.
2. Track-end crossing: `_fseek`'s own track seek opens a new window and the repeats that follow are dropped the same way.
3. Unreadable position right after a change (`:1111-1113`), silent.
4. Stale position on repeat (room has not applied the last position seek), not modelled by the fakes.
5. Room refuses the seek (logged at ERROR already).
