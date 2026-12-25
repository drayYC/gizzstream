# Discovery notes: paper-scenes, area SETTINGS (main at e8965d5)

Nothing was run. Everything comes from reading the code. Paths are relative to `/Users/drayensor/dev/gizzstream/`.

## Brief claims checked

- `_checked_field` accepts only names of `scenes.SCENES`: holds. The line differs: the function is at `timemachine/ui/settings.py:83` and its `scenes` check at :93-96.
- `_checked_cues` (:126), same rule: holds (`settings.py:126-140`, the check at :133).
- One unknown name drops the whole list, so `["roses", "drive"]` is lost: holds (`settings.py:94-96`, `:167-171`).
- `scenes.band_scenes` gives an owner's list on unchecked: holds (`timemachine/ui/scenes.py:1566-1582`).
- `viz.make_scene` raises for an unknown name: holds, a `KeyError` (`timemachine/ui/viz.py:325`).
- Six names in both tables (`tiedye`, `liquid`, `kaleido`, `tunnel`, `scope`, `scales`): holds (`papermoon/program.py:8-25`, `scenes.py:1512-1519`).
- `program.py` has `order`, `scene_for`, `cue`, `known`, `make`, `OLD`, `SCENES`, all pure but `make`: holds (:124, :148, :139, :112, :117, :86, :8).
- Ruling 3, the paper look reads old names through `program.OLD`, a name in both tables as the new one: holds with no change to `program`. `OLD` has none of the six as a key, so `known()` keeps them (`program.py:86-114`).
- Ruling 8 (`art: false` leaves Band art out, owner's cues included): this is new behaviour. Today `art` only switches the overlay (`settings.py:226`, `overlay.py:82-85`). `program.order(art=False)` covers the list only, not cues (see Risks).
- GZ-D-054 is ruling 3, newer ones from GZ-D-062: holds. 061 is the highest in `docs/`. No 062 or later exists, and the only mentions of 054 are in this brief (:126, :159).

Nothing found contradicts a requirement.

## 1. settings.py

- **Fields.** `BAND_FIELDS` = name, accent, palette, scenes, years, eras, cues (:26); `gel` is checked apart (:32, :91, :167).
- **`scenes`** (:93-96): a non-empty list or tuple, every item a `str` in `scenes.SCENES`. Else None.
- **`cues`** (:126-140): 1 to 64 rows of `[1 to 32 words, scene]`, scene in `scenes.SCENES`, words stored as `scenes.cue_words` makes them (:135). Any bad row gives None.
- **Dropping.** `validate_bands` (:143-174): a None result drops that one field with `ui.json: bands field %s.%s is not valid; dropped` (:169). The other fields stay. An entry with nothing left is left out (:172).
- **`art`**: default True (:50); a bool check in `load` (:195, :198-204); `apply` calls `overlay.set_enabled(settings.art)` (:226).
- **`look`, `paper_fps`**: read in `load` (:205-214); `LOOK_KEYS` (:35). Readers of `look`: `app.py:261`, `:577`, `:1388`.
- **Save** (:254-298): starts from `out = dict(settings.file)`, the file as loaded (:268). `look` and `paper_fps` come from disk now (:269-274). A `SETTING_KEYS` key is written only if it differs from `settings.loaded` (:275-283). `art` is never added by itself (:277-281). So unknown keys, bad entries and owners' band lists stay as written.
- `loaded` is a deep copy of the checked values (:218). `bands` stays equal to it only if nobody changes `settings.bands` in place.

## 2. Who uses the values

| Function | In, out | Unknown name today | Look |
| --- | --- | --- | --- |
| `theme.set_overrides` (`theme.py:167`) | the whole `bands` mapping or None; stored in a global | not checked | both |
| `scenes.band_scenes` (`scenes.py:1566`) | collection, overrides (None = the global); a new list: owner's, else `BAND_SCENES`, else `GENERAL` | passed on | both |
| `viz.show_scenes` (`viz.py:305`) | collection, date; the same list rotated so the home scene (not in `NOT_HOME`, by position) is first | passed on | both |
| `scenes.cue_for` (`scenes.py:1590`) | title, owner rows; scene of the first matching row, owner's first, then `CUES` | returned as it is | via `next_scene` |
| `scenes.next_scene` (`scenes.py:1606`) | names, step, n, N, title, elapsed, collection, cues; a name | a cued name not in `SCENES` falls to deep/next (:1619); names from the list are not checked | today decides; paper still calls it |
| `scenes.other_scene` (`scenes.py:1627`) | names, current, step; a different name or None | not checked | same |
| `viz.make_scene` (`viz.py:320`) | name, show, colors, track; a scene | `KeyError` | today's pictures |
| `overlay.set_enabled` (`overlay.py:82`) | bool; global, read by `enabled()` (:88) | n/a | today only |
| `papermoon.looks.set_own` (`looks.py:133`) | the whole `bands` mapping; fills `OWN` for `gel`, `palette`, `eras` | ignores `scenes` and `cues` | paper (`push.py:35`) |

Call sites:

- Controller: `self.bands = settings.bands` (`states.py:197`); `_pick_scene` passes the owner's `scenes` through `viz.show_scenes` and `cues` to `next_scene` (`states.py:1352-1363`).
- `records.py:30` (`show_scenes(...)[0]`) and `:32` (`band_scenes`, artist picture) make today's record art. `screens.py:278-284` uses `show_scenes` and `make_scene`.
- `tools/art_pack.py:272` calls `scenes.band_scenes(band)`.
- Nothing in the app calls `papermoon.program` yet. Only `tools/papermoon/` does.
- `settings.art` reaches nothing in the paper drawing today. The app holds `self.settings`, so the new code can read it there.

## 3. Names

- **`scenes.SCENES`, 28** (`scenes.py:1512-1519`): swirl, sunburst, plasma, oil, kaleido, nonagon, ripple, tunnel, trails, liquid, milk, scope, stars, fire, drip, storm, aurora, dvd, lino, rings, scales, fuzz, tiedye, roses, flash, strings, infinity, fuse.
- **`program.SCENES`, 16** (`program.py:8-25`): rose, art, tiedye, liquid, dish, drive, sea, works, feathers, scope, tunnel, kaleido, rays, donuts, scales, bounce.
- **In both, 6:** tiedye, liquid, kaleido, tunnel, scope, scales.
- **Paper only, 10:** rose, art, dish, drive, sea, works, feathers, rays, donuts, bounce.
- **`program.OLD`, 22** (`program.py:86-109`), all of today's other names: swirl>tiedye, sunburst>rays, plasma>dish, oil>dish, nonagon>tunnel, ripple>sea, trails>rose, milk>liquid, stars>tunnel, fire>liquid, drip>liquid, storm>scope, aurora>dish, dvd>bounce, lino>feathers, rings>donuts, fuzz>scope, roses>art, flash>art, strings>scope, infinity>kaleido, fuse>rays.

### Least change for ruling 3 (a proposal, not tested)

1. In `scenes.py`, add a literal of the ten paper-only names. Do not add them to `scenes.SCENES` (`test/test_ui_app.py:2838-2843` pins 28). Do not import `program` from `settings` or `scenes` (see section 5). A new test should assert that the literal equals `set(program.SCENES) - set(scenes.SCENES)`.
2. `settings.py:95` and `:133`: accept `n in scenes.SCENES or n in <the literal>`.
3. `scenes.band_scenes` (:1579-1582): drop only the paper-only names, before the empty check, so "none left" falls to the band's normal list. Other unknown names must still pass through: `test/test_ui_engine.py:963-968` expects `nonesuch` to reach `make_scene`. This covers the Controller, `records`, `screens` and the sheet tool.
4. `scenes.cue_for` (:1596-1602): skip a row whose scene is paper-only, so later rows and the built-in `CUES` still answer. The guard at :1619 alone is not enough: it jumps straight to deep/next.
5. Paper look: feed `program.order(own=...)` and `scene_for(own_cues=...)` from the raw `settings.bands[code]`, not from `band_scenes`. `known()` translates old names and drops repeats. Today's look keeps repeats.

Today's pictures and choices stay the same for every file that validates today, because none can hold a paper-only name.

## 4. Docs that go stale

### docs/UI.md

| Heading, line | What goes stale |
| --- | --- |
| Intro :35-36, "The scenes" :108 | `scenes.py` and `artpack.py` described for today's scenes only |
| Colors by era, `cues` :178-181 | cue rows may also name the sixteen; which look reads what |
| Overrides :196-225 | accepted names, `OLD`, skip in today's look; :219-223 ("names are not checked", controller passes `cues` to `next_scene`) covers today only |
| Adding a scene :227-309 | today's look only; needs the OV-36 rule for the paper look |
| The app :917-921 | track change melts every time; a slow scene "turns Ambient off until restart" |
| Which scene ambient shows next :934-959 | today's rules only |
| Threads :991 | the `ui-prebuild` job list for the paper look |
| Settings :1049, :1053 | `art` also removes Band art; "scene names that exist" |
| The paper look :1081-1084 | "one full-screen picture, the rose" |
| :1129, :1152 | "A rose comes back open"; the slow-scene guard "works as before" |
| :1190-1196 | "the rose, whatever scene the controller names"; what is made ahead |
| What was decided :1248-1277 | new GZ-D-054 and 062+ bullets |
| Art packs :1508-1561 | stencils and parade, `dvd` icon, 80 s clock and `art` are today's look; paper reads fewer fields (OV-40) |
| Art packs :1580-1581 | `sheet` draws the paper look by default, `--look now` |

### Other files

| File, line | What goes stale |
| --- | --- |
| `docs/ARCHITECTURE.md:50` (Layers) | import list: new `paper_art`, what hands `program` to the Controller |
| `docs/ARCHITECTURE.md:73` | paper jobs: "the stage, the Dial, the rose and the postmark" |
| `:205`, `:207`, `:221-222` | today's scene count, rules, art packs and overlay, unscoped |
| `:220` Warm path | how paper scenes are made ahead |
| `:225` Settings | scene names in both looks, `art` |
| `:226` Paper look | "one full-screen picture (the rose)"; :231 `on_slow_scene` in paper |
| `docs/CONTEXT.md:64`, `:77` | only one full-screen picture, a rose |
| `docs/CODEMAP.md:46`, `:75`, `:200` | scene lists; a new `paper_art.py`; the `plans/paper-scenes/` folder |
| `agents/IMPLEMENTATION.md:16` | new change-log entry on top; old entries (:26) are history |

### Tests that pin the docs

- `UI.md` must keep exactly one ```` ```python ```` block (`test/test_ui_engine.py:1719-1721`). A paper-look example in "Adding a scene" must not be a second one.
- The "The paper look" request table must equal `paper.KINDS` and `AFTER` (`test_paper_stage.py:3357`, `test_paper_lists.py:2871`).
- Keep the decision bullets for 047-053 and 058-061, and that IMPLEMENTATION string (`test_paper_engine.py:2718`, `test_paper_lists.py:2897-2901`). The Settings table keeps `look`, `paper_fps` and `gel`.

## 5. Decision numbers and import rules

### Numbers

- **GZ-D:** highest in use 061. 055 and 056 are unused but were reserved for later builds (`plans/paper-stage/BRIEF.md:169-170`). New ones from 062.
- **D:** highest in use D-651 (`docs/ARCHITECTURE.md:259`, `plans/favorites/AMENDMENTS.md:45`). D-652 appears only as "next free", so D-652 is next.
- **Form:** `- **GZ-D-0nn.** text` under `docs/UI.md` "What was decided", cited inline elsewhere; `agents/IMPLEMENTATION.md` entries end "(decisions ...)". D numbers are cited inline as `(D-641)`.

### Import rules that bind

- **`import_bound`** (`test/test_ui_app.py:3571-3641`): module-level imports in every `ui/*.py` but `app.py` and `adapters.py` are stdlib, numpy, PIL or `timemachine.ui.*`. `livemusic` is refused at any level.
- **`settings.py`:** the text `papermoon` must not appear anywhere in the file, comments included (`test/test_paper_engine.py:603-604`). Its docstring (:10) lists its imports.
- **Today's look loads no `timemachine.ui.paper*`** (`test/test_paper_stage.py:1120-1139`). The prefix matches `paper`, `paper_lists`, `papermoon` and a new `paper_art`. So `scenes`, `settings`, `states`, `anim` and `app` must not import them at module level (also `ARCHITECTURE.md:50`). See also `test_paper_lists.py:1829-1852` (notice with `papermoon` blocked).
- **`states.py`:** no thread, network, player, `prebuild`, `render` or `display` import at any level (`test/test_viz_scenes.py:1652-1694`). Brief ruling 1 adds: nothing of `papermoon`.
- **`scenes.py`:** `GENERAL`, `BAND_SCENES`, `DEEP`, `BAND_DEEP`, `NOT_HOME`, `CUES` stay literals (`test_viz_scenes.py:679-686`); `scenes`, `viz`, `theme`, `artpack` import in any order and open no image (:1624).
- **`papermoon/`:** unchanged, byte for byte with the design (`test_paper_engine.py:199`, :242).
- **`paper.py`** is the existing place that imports `papermoon` (`paper.py:22-25`). A `ui/paper_art.py` may do the same if only paper-look code imports it.

## Risks and traps

1. **Do not filter `settings.bands`.** An in-place change makes it differ from `loaded`, and the next save rewrites the owner's file without the paper names (`settings.py:218`, :282). Filter where it is used.
2. **A paper-only name without the `band_scenes` filter** reaches `make_scene` and raises `KeyError` in today's look, and in the paper look's fallback to today's pictures.
3. **`art: false` and cues.** `program.scene_for` takes a cued scene even if it is not in `names` (`program.py:154-158`), and `cue()` knows nothing of `art`. Remove owner rows whose `known([scene])` is `["art"]` before passing `own_cues`. Built-in `CUES` and the deep lists never give `art`.
4. **The same bypass hits ruling 10 and failed scenes:** cues and `BANDS_DEEP` can ask for a scene removed from `names`. The choice function must filter its result too (`program.py:159-167`).
5. **Non-ASCII cue words (inferred, not run).** `settings` keeps unicode letters (`scenes.py:1587`), but `program.cue` strips all but `a-z0-9` (:141-143). A word with no ASCII letter or digit becomes `""` and the search is for two spaces, which a title ending in punctuation contains. Such a row can then match the wrong songs. Fix from outside by dropping those words before passing them.
6. **`sheet` uses `band_scenes`** (`tools/art_pack.py:272`), so `--look now` picks up the filter. The reader of `scenes` in `ui.json` there is the runner's global overrides, which a CLI run never sets (no `set_overrides` call found in the tool).
