# Discovery notes: viz-scenes, area ART PACKS, SETTINGS, PACKAGING

Read-only. Repo at main 0ded49c. Sources: BRIEF.md, docs/CONTEXT.md, docs/ARCHITECTURE.md, design/gizz_art.py, design/SPEC-VIZ.md (4-8), design/gizz_viz2.py, design/art/*/pack.json, ui/settings.py, ui/theme.py, ui/scenes.py, ui/records.py, setup.py, updater.py, tests.
Not verified because I cannot run commands: byte sizes, PNG pixel sizes, conversion timings, PIL exception classes (see "Hand back to orchestrator").

## Brief claims checked

| Claim | Result |
|---|---|
| `BAND_FIELDS = ("name","accent","palette","scenes","years")` at settings.py:23 | confirmed (`SETTING_KEYS` is :24) |
| `validate_bands` at :80, drops a bad field whole | confirmed (:80-108; per-field drop at :101-105) |
| `scenes` names checked against `scenes.SCENES` at :70-73 | confirmed (:70-73) |
| setup.py `package_data` at :61, lists every data file by name | confirmed (:61-79: fonts, licenses, `metadata/*`, `options.txt`, `.latest_tag`). The editable install on the box cannot be checked here. |
| Updater: git checkout, never `git clean`, `:368`, `:560-569` | confirmed. :368 is `checkout --no-overwrite-ignore --detach`. :560 is the "git clean is never run" comment. :566-569 is `read-tree` then `checkout -f --detach`. |
| Updater touches only its own files in `~/.gizzstream` (`update.json`, journal, `healthy`, `rolled-back`) | confirmed, plus `update.lock` (ARCHITECTURE.md:107). `default_data_dir` is updater.py:144-145. Nothing in updater.py names an `art` folder. |
| `~/.gizzstream/art/` survives Update and rollback | holds by reading the code (no code touches it). I ran no update. |
| art/: 5 bands | confirmed: GratefulDead, KingGizzardAndTheLizardWizard, BillyStrings, WidespreadPanic, Phish |
| art/: 22 original drawings | confirmed as 22 PNG files. By count: GratefulDead 6, BillyStrings 7, KingGizzard 4, WidespreadPanic 3, Phish 2. That is 10 stencil entries and 14 sprite entries over 12 sprite files. SPEC-VIZ.md:45 agrees ("10 stencils, 12 sprite files"). |
| art/: 203 KB | not verifiable here. SPEC-VIZ.md:377 says "(verified)". See "Hand back". |
| `gizz_art`: `Overlay`, `ambient_picture`, `add`, `check`, `sheet`, `bench` are build 2 | confirmed. No build-1 function calls any of them (details in section 1). |

## 1. design/gizz_art.py (679 lines)

Imports: json, logging, math, os, sys, numpy, `PIL.Image`, `PIL.ImageFilter`, `timemachine.ui.viz`. All are allowed by import_bound (section 5). `LOG = logging.getLogger(__name__)` at :34.

Constants (:36-50)
- `USER_ROOT = ~/.gizzstream/art`.
- `BUILTIN_ROOT = dirname(abspath(__file__))/art`, computed at import, the same pattern as `theme.FONTS_DIR` (theme.py:22).
- `PREVIEW_ROOT` is a hook for the build-2 `sheet`.
- `_roots()` (:42-43) calls `expanduser` at call time, so a test's HOME applies.
- `MAX_FILE` 300 KB, `MAX_SIDE` 1024, `MAX_ITEMS` 8, `SPRITE_MAX_H` 48, `INK` (8,8,16).

Per function:
- **`_clamp`, `_names`** (:72-80). `_clamp` returns the default on TypeError or ValueError only. `_names` keeps the string items of a list.
- **`_image_path`** (:83-95). The checks run in this order:
  - `file` must be a str, equal to its own basename, and end in `.png` (case-insensitive).
  - `isfile`.
  - `getsize <= 300 KB`.
  - It returns the path, or None with one problem string.
- **`read_manifest(folder)`** (:98-141). Returns `(manifest, problems)`, or `(None, [one line])`.
  - A missing or broken pack.json gives None. The caught errors are OSError and ValueError. A non-dict or a `pack` value other than 1 also gives None.
  - Output keys are `stencils`, `sprites`, `title` (cut to 60 characters) and `icon` (a path or None).
  - Stencil entry: `path`, `size` 40..112 (default 96), `invert`, `scenes`.
  - Sprite entry: `path`, `frames` 1..8, `height` 0..48, `count` 1..8, `lane` top/mid/bottom, `speed` 2..14, `dir` 1 or -1, `bob` 0..10, `gap` 0..80, `fps` 0.5..6, `colors` keep/band/accent, `outline`, `wallpaper` (default True), `scenes`.
  - Only the first 8 raw entries of each list are read, taken before validation.
  - `replace` is not in the manifest.
  - Nothing is decoded and nothing is logged here.
- **`find_pack`** (:144-150). The first root with `<root>/<collection>/pack.json`, or None. Nothing calls it: `pack_for` and `icon_mask` repeat the loop. The brief lists it as build 1, so port it, test it, and let `pack_for` use it or drop it.
- **`_open`** (:154-158). `Image.open`, reject `max(size) > 1024` (a header-only check, before the pixels decode), then `.convert("RGBA")`.
- **`convert_stencil(path, size=96, invert=False)`** (:167-190). Returns a `(128,160)` uint8 array. 0 is outside the shape and 255 inside, with a soft edge, centered, at most `size` high and 148 wide.
  - It uses alpha when the image has any (min alpha < 250). Otherwise it reads dark on light as the shape (`invert` flips that).
  - An empty image raises ValueError.
  - It needs `viz.W` and `viz.H`, which exist (viz.py:20, `W, H = 160, 128`).
- **`convert_sprite(path, frames, height, colors, outline, palette, accent)`** (:193-244). Returns a list of RGBA frames.
  - Source up to 64 px high is pixel art (integer scale, NEAREST). Larger art is scaled with LANCZOS and cut to 6 colors.
  - Alpha is hard (>=128). Colors snap to RGB565 levels. A 1 px dark outline is added.
  - `colors="band"` needs `palette`. `colors="accent"` needs `accent`. Without them the code silently falls back to "keep".
- **`Pack(folder, palette, accent)`** (:247-278). Calls `read_manifest`, then converts every stencil and sprite and catches (OSError, ValueError) per entry.
  - Failures go to `self.problems`.
  - For each stencil it also builds `fade`, nine arrays (`mask*k//LEVELS`, k=0..8, 128x160 uint8). Only the build-2 `Overlay` uses `fade`.
  - `LEVELS` (:68) is an overlay constant that `Pack` needs.
  - `self.title` is not set when the manifest is None.
  - `disk_bytes` is only used by `check` (build 2).
  - Build 1 uses stencil conversion only in `icon_mask`, which reads the PNG itself.
- **`pack_for(collection, palette, accent, roots)`** (:284-308). Returns a merged `Pack` or None.
  - The cache is the module dict `_packs` (:281), keyed `(collection, tuple(roots or ()))`. A None result is cached too. The palette and accent are not in the key.
  - Per root, owner first and built-in second: it needs `pack.json`, builds a `Pack`, and logs each problem with `LOG.warning("art pack %s: %s", collection, problem[:120])`.
  - An empty pack is skipped (`if not pack: continue`, :298-299).
  - The first non-empty pack is kept. If its pack.json has `"replace": true` (`_stands_alone`, :311-316, which re-reads the file and needs `is True`) the loop stops. Otherwise the later pack's items are appended and cut to 8 each (:305-306). The cut is silent, so 8 owner sprites hide the built-in ones with no log line.
  - A missing folder is silent.
  - No lock.
- **`icon_mask(collection, box_w, box_h, roots)`** (:319-348). Returns a bool mask no larger than the box, or None.
  - Per root, owner first: it reads the manifest and takes `icon`, else the first stencil path. It stops at the first root that gives a path.
  - It opens the PNG with `_open` and catches OSError and ValueError, returning None on failure. A failed icon does not try the next candidate.
  - Alpha is used when present, otherwise dark on light. The mask is cropped, scaled with LANCZOS, and thresholded at 150.
  - It is not cached: every call re-reads pack.json and decodes the image.
  - It logs nothing. The problems from `read_manifest` are discarded (`manifest, _`). It ignores `replace` and the stencil's `invert`.
  - An empty or None `collection` gives None.
- **Build 2, leave out:** `Overlay` and its constants (`SHIFT`, `GLOW`, `BARE`, `CYCLE`, `STENCIL_IN`, `STENCIL_OUT`, `FADE`, `PARADE_IN`, `PARADE_OUT`), `ambient_picture`, `_cut_background`, `_to_stencil`, `add`, `_packs_in`, `check`, `sheet`, `bench`, and the CLI. `math` and `sys` are used only by those.

First use of packs
- **`roses` and `flash`** (gizz_viz2.py:1286-1327). `_Wallpaper.setup()` calls `pack_for(self.collection, self.colors, None)`.
  - Cold, this reads two pack.json files (the owner's and the built-in), `stat`s every referenced PNG, decodes and converts every sprite and every stencil of the first non-empty pack plus the built-in pack, and builds the stencil `fade` tables. It uses only `images[0]` of sprites whose `wallpaper` is True. It then quantizes a tile.
  - The class attribute `collection` is fixed: Roses = "GratefulDead" (:1341), Flash = "BillyStrings" (:1334). It is not the show's band.
- **`dvd`** (:886-897). `setup()` calls `icon_mask(_context["collection"], round(46*k), round(30*k))`. In the reference `_context` is a global set by `make_scene2` to the show's collection. In the build this becomes `self.collection` (ruling 9). Every `dvd` setup repeats the manifest read and the decode.
- **Which thread runs it:** scene setup runs wherever the scene is made.
  - `warmed_scene` and the `ui-prebuild` builder (ruling 8).
  - `records.art` (records.py:18-33), called from anim.py:255 and prebuild.py:211. `flash` is Billy's first scene and is not in NOT_HOME, so it can be a record's home scene. `roses` is Dead's second scene and can be one too. A record can therefore trigger first-use pack I/O.
  - `dvd` is in NOT_HOME and `GENERAL2`, so any band without a table entry can reach it (`icon_mask` returns None for no pack, so a small record is drawn).
- `records.art` caches by `(collection, date, scene)` (records.py:15, 26). Owner art added later needs a restart, which H4 already does.

## 2. design/art/ and the pack format

Built-in pack.json files: 5 files, all `"pack": 1` and `"title": "Built-in art (original drawings)"`. They use only these keys: `file`, `size` (stencils), `frames`, `height`, `count`, `lane`, `speed`, `bob`, `gap`, `fps`, `wallpaper` (sprites). None has `icon`, `replace`, `scenes`, `invert`, `colors`, `outline` or `dir`. Every `file` named exists on disk. Nothing would be dropped by the reader (by reading only).

| Band | Stencils (size) | Sprites (height, count, lane, notes) |
|---|---|---|
| GratefulDead | rose-stencil 106, bolt-stencil 110, turtle-stencil 100 | rose 40/4/bottom; turtle frames 2, 34/3/bottom, fps 2; bolt 40/5/top |
| KingGizzardAndTheLizardWizard | gator-stencil 60, nonagon-eye 110 | gator frames 4, 30/2/mid, fps 5; gator frames 4, 22/3/bottom, `wallpaper:false`; bolt 36/4/top, `wallpaper:false` |
| Phish | donuts-stencil 100 | donut 30/5/bottom; donut 22/6/top, `wallpaper:false` (the same file twice, two sizes) |
| BillyStrings | goat-stencil 110, banjo-stencil 108 | goat 44/3; rose 36/4; dagger 40/4 top; star 30/5 top; banjo 44/3 |
| WidespreadPanic | burst-stencil 110, bolt-stencil 106 | firecracker frames 2, 40/4, fps 6 |

Consequences:
- With no `icon` key, `dvd` bounces each band's first stencil: rose, gator-stencil, donuts, goat, burst. Dead & Co, JRAD and DSO have no pack and keep their shipped lists (no `dvd`).
- The gator-stencil is `size: 60`, which does not affect `icon_mask` (it scales to the box).
- The two Phish donut entries are not deduplicated. That is harmless because the second has `wallpaper: false`.
- With the reference's fixed pack per wallpaper scene (Roses = GratefulDead, Flash = BillyStrings), the `wallpaper: false` flags on the Gizzard and Phish sprites do nothing in build 1.
- The folder names match the keys of `theme.BANDS` (theme.py:80-127) and `scenes.BAND_SCENES` (scenes.py:303-310) exactly.
- The folders have no `__init__.py`. Do not add one: `test_every_package_folder_is_listed` (test_wifi_packaging.py:32-40) would then require listing it.

Differences between sources (the code wins where it conflicts with prose; ruling 10 and SPEC 7.4 agree with each other):

| # | Item | What the sources say |
|---|---|---|
| 1 | Lookup order | gizz_art.py:9 docstring says "first hit wins, per band". SPEC 7.4, ruling 10 and `pack_for` say the owner's images first, then the built-in ones after, as one pack. The code matches the spec. Only `find_pack` is first-hit. |
| 2 | `replace` | Spec: "your pack stands alone". Code: only if the owner pack has at least one valid item (:298-299). An owner pack with `replace: true` and all entries bad falls back to the built-in art. Code reads `is True` from a second file read. |
| 3 | Limit on 8 items | Spec: at most 8 each per band. Code cuts to 8 after the merge with no log, so a full owner pack hides the built-in ones. It also cuts the raw list to 8 before validation. |
| 4 | `pack: 1` | `raw.get("pack") != 1` accepts `true` and `1.0`. Harmless. |
| 5 | `wallpaper` | `bool(...)`: the string `"false"` counts as True. `0` and `false` opt out. |
| 6 | `colors: accent` on wallpapers | Spec has the option. The reference wallpaper passes `accent=None`, so the code falls back to "keep". Wallpaper sprites also get the show's era palette, which is not in the cache key, so the first caller's palette is frozen for `colors: band`. The built-in art never uses `colors`, so the pixels are the same. |
| 7 | When conversion happens | Spec 7.4: "once, when the band first plays". Code: at the first `roses`, `flash` or (icon only) `dvd` setup, not at band start. |
| 8 | Log lines | "One log line per problem": `pack_for` does this once per process (the `_packs` cache). `icon_mask` logs nothing. Uncaught errors (section 2, safety) log nothing. |
| 9 | Icon order | Ruling 11: pack `icon`, else first stencil, else a small record. The code does that per root, owner root first, then built-in root. An owner pack with no icon and no stencil falls through to the built-in's first stencil, ignoring `replace`. A broken owner icon file falls to the owner's first stencil with no log line. A decode failure gives a record without trying the next candidate. |
| 10 | `cues` shape | SPEC 6:239 says "a `cues` object". Ruling 7 says a list of `[[words...], scene]` pairs. The reference `CUES` is a list of `(tuple, scene)`. Use the brief's list form. |
| 11 | `art` key | SPEC 7.5 and 8 add a top-level `art` key to ui.json. Ruling 1 gives it to build 2. Leave it out. |

Safety of owner-supplied files (read from the code; none of it run)
- **Path escape in `file`: blocked.** `basename(name) != name` rejects separators and `..`, and the `.png` suffix is required (:85). A leading-dot or odd name stays inside the folder.
- **`collection` is not checked** before `os.path.join(root, collection)` (:147, :292, :326). A name like `../x` or an absolute path would leave the art root. The source is the options file or archive names, so it is low risk. Add a guard: `collection == basename(collection)` and not starting with ".".
- **Symlinks.** `isfile` and `getsize` follow links, so `x.png` can point outside the folder. The 300 KB cap applies to the target. The only effect is that the target is decoded as an image. A device node or FIFO fails `isfile`. Low risk. Optional: refuse a non-regular lstat or a realpath outside the folder.
- **Decompression bombs.** The 300 KB file cap and the 1024 px side check happen before pixels decode, so a normal decode is bounded (a 1024x1024 RGBA frame is about 4 MB). `Image.open` itself raises `DecompressionBombError` above twice `MAX_IMAGE_PIXELS` (Pillow docs confirm; see Sources). I believe that class derives from Exception, not OSError or ValueError, so `Pack` and `icon_mask` would not catch it. Treat this as unverified and test it.
- **Exceptions that escape the reader** (these would break `Scene.setup()` and so the scene):
  - `"size": 1e999` in JSON parses to `inf`. `int(inf)` raises OverflowError, which `_clamp` does not catch (:72-76). Float fields cannot overflow that way, but int fields (`size`, `frames`, `height`, `count`, `gap`) can.
  - `"stencils": 5` or a dict. `(raw.get("stencils") or [])[:8]` raises TypeError (:111, :120).
  - A corrupt PNG may raise something other than OSError or ValueError, for example SyntaxError from a Pillow plugin. Unverified.
  - `icon_mask` calls `read_manifest` outside its try block.
  - Recommendation: catch `Exception` per entry, and wrap `pack_for` and `icon_mask` so any failure logs once and caches None.
- **Wrong types in the JSON** are otherwise handled: `_clamp` gives the default, `_names` ignores a non-list, `lane` and `colors` fall back to defaults.
- **No cap on pack.json size** (`json.load` reads it all). Optional cap, for example 64 KB.
- **Log text.** `problem[:120]` can include the owner's `file` value (`{name!r}`) and, for OSError, a Pillow message with the full path (`{e}` at :261, :270). The repo convention logs the error type only (settings.py:123, 163, 170, 200; test_ui_app.py:938-940 checks that no path appears). Use `type(e).__name__` for OSError.

## 3. settings.py, `eras`, `cues`

- **A bad field today.**
  - `validate_bands` (:80-108) walks each entry's fields. `_checked_field` (:61-77) returns the stored form or None. None logs `ui.json: bands field %s.%s is not valid; dropped` (:103) and skips the field. An entry with no good fields is not kept (:106).
  - An unknown field name is logged and dropped the same way (:101), so `eras` and `cues` are dropped today.
  - A whole bad entry logs once (:94, :97). A non-dict `bands` returns `{}` with one line (:89-90).
  - `load(path, known)` calls it at :139. `app.main` calls `ui_settings.load(known=collections)` and `ui_settings.apply(settings)` at app.py:1174-1175.
  - `apply` does `theme.set_overrides(settings.bands or None)` (settings.py:145-147, theme.py:146-151).
  - The file on disk is never rewritten from the validated `bands`: `save()` keeps the owner's file as loaded (:184-188), so dropped fields survive in the file.
- **How overrides are read.**
  - `theme._override` (theme.py:159-167) returns None for a missing, None or empty value, and uses the module overrides when called with None.
  - `theme.band` reads name, accent and palette (:192-201).
  - `theme.year_range` reads `years` (:204-211).
  - `scenes.band_scenes` reads `scenes` through `theme.overrides()` (scenes.py:314-330). It imports `theme` inside the function because `theme` imports `viz` at its top (theme.py:12).
- **To add `eras` and `cues`.**
  - Add both names to `BAND_FIELDS` (:23) and branches to `_checked_field`.
  - Update the docstring at :80-87 and docs/UI.md:96-106.
  - **`eras` shape.** In `gizz_viz2.py:1423-1439`, `ERAS` is `{collection: [(year, [4 colors]), ...]}`. `era_palette` (:1475-1487) loops `for first, colors in rows` and the last row with `first <= year` wins, so rows must ascend.
    - JSON form: `[[1972, [[235,35,60],[255,236,214],[40,90,235],[14,16,70]]], ...]`, a list of `[int year, 4 colors]`.
    - Check:
      - A non-empty list.
      - Each row is a pair, with the year an int (use `_is_int`, which excludes bool) in a sane range.
      - The colors pass the same test as `palette` (:67-69).
    - Store as lists. `show_colors` converts to tuples.
    - Sort ascending or require ascending, drop duplicates, and add a row-count cap.
  - **`cues` shape** (ruling 7). A list of `[[words...], scene]` pairs.
    - Check:
      - A non-empty list of pairs.
      - Words are a non-empty list of non-empty str, already in the form `cue_for` produces: lower-case, letters and digits and single spaces (:1507-1511). A key with capitals or punctuation can never match.
      - The scene is in `scenes.SCENES` (settings already imports `scenes`, so no new cycle).
      - Caps on counts.
    - `cue_for(title, cues)` uses `cues or CUES`, so a plain pass-through would replace the built-ins. Ruling 7 says "before the built-in ones", so the caller (or `next_scene`) must concatenate owner rows and `CUES`.
  - **Import cycles.** `settings` imports `scenes` and `theme` (settings.py:17). `theme` imports `viz` only. `eras` needs nothing more. `show_colors` lives in `theme` and must not import `scenes`. The controller reads `cues` through `theme.overrides()`. `states.py` is documented to import only `screens`, `theme` and `anim` (ARCHITECTURE.md:42). A new `scenes` import there is allowed by import_bound but needs a doc update. Treat that as a hint for the controller area.
- **Existing tests that will break or need extending**
  - test_ui_app.py:2827-2832: `assert len(names) == 9` for `scenes.SCENES`. It fails once `SCENES` holds 28 names.
  - test_ui_app.py:2803-2824: `assert len(caplog.records) == 5 + 1 + 1 + 1` for a fixed bad-input dict. Any new good field or new log line there changes the count, so keep the new tests separate.

## 4. Packaging

- `setup.py:61-79`: `package_data = {"timemachine": [...]}`, paths relative to `timemachine/` and listed one file per line. `package_dir` and `packages` already include `timemachine.ui` (:16-31). The art needs no new package: add 27 entries, 5 `ui/art/<Collection>/pack.json` and 22 PNGs (for example `"ui/art/GratefulDead/rose.png"`).
- **Keep `package_data` a literal.** Two tests read `setup()` with `ast.literal_eval` and silently skip non-literal arguments (test_ui_engine.py:42-56, test_wifi_packaging.py:10-22). A computed or glob-built list would vanish from the test's view and give a KeyError. Glob strings are literal, but a "lists every file" test would then need to expand them. Recommend the explicit list, as for fonts.
- test_ui_engine.py:59-72 `test_packaging` is the model for the new test. It checks the wanted font entries are in `package_data` and every `fonts/` entry is a file. Add the same for `ui/art/`: every file under `timemachine/ui/art` is listed and every listed `ui/art/` entry is a file.
- `.gitignore` has no `*.png` or `*.json` rule, so the art is tracked. There is no MANIFEST.in, pyproject.toml or setup.cfg. `docs/CODEMAP.md:43-56` lists the ui files and should add `artpack.py` and the `art/` folder (no test enforces it).
- **How fonts are located at run time** (the pattern for data files). `theme.FONTS_DIR = join(dirname(dirname(abspath(__file__))), "fonts")` (theme.py:22), then `_font` joins the file name (:47-52). Use `join(dirname(abspath(__file__)), "art")` for `BUILTIN_ROOT`, as gizz_art does (:37). The editable install on the box reads the checkout.
- After the build merges, an update that changes `setup.py` runs `pip install -e .` once (`_install_files_changed`, updater.py:630-632). Expect that.

## 5. Logging, ~/.gizzstream, import_bound, updater

- **Logging.** Modules use `logger = logging.getLogger(__name__)` (adapters, app, display, input, render, settings, states). Only prebuild uses the name `LOG`. gizz_art uses `LOG`. Either name works. Warnings carry the error type only, not paths or values (settings.py:123, 163, 170, 200).
- **Finding the folder.**
  - settings.py:21 `FOLDER = ".gizzstream"` and `default_path()` (:44-46) use `os.path.expanduser("~")` at call time.
  - updater.py:144-145 does the same.
  - app.py:1139 and display.py:30 use `os.getenv("HOME")`.
  - `_roots()` in gizz_art (:42-43) follows the `expanduser` pattern.
- **HOME in tests.** There is no global HOME override in conftest.py (no match). Tests set it with `monkeypatch.setenv("HOME", str(tmp_path))` (for example the `home` fixture at test_ui_app.py:56-62; also test_ui_menus.py:107 and test_ui_render.py:152). Subprocess probes pass `HOME` in `env` (test_ui_screens.py:253).
  - Risk: any pack or pixel test that does not set HOME would read the Mac's real `~/.gizzstream/art` (the owner's art) and change pixels. The reference-vs-port tests for `roses`, `flash` and `dvd` must pin HOME to an empty temp folder for both sides, or pass `roots=`.
  - The reference `gizz_art` has its own `_packs` cache and `BUILTIN_ROOT = design/art`. A byte-identical copy of the art in `timemachine/ui/art` is assumed.
- **import_bound** (test_ui_app.py:3538-3623, ARCHITECTURE.md:39).
  - Module-level imports in `timemachine/ui/*.py`, except app.py and adapters.py, may be the standard library, numpy, PIL, and `timemachine.ui` and `timemachine.ui.*`. `text.py` alone may also import `timemachine.showdata`.
  - So `artpack.py` may import json, logging, os, threading, numpy, PIL and `timemachine.ui.viz`. It must not import `config`, `showdata` or anything outside `ui`. Imports inside functions are not checked, and nothing may import `livemusic` at any level.
  - `artpack` must decode nothing at import. The import-light probe (test_ui_screens.py:207-236) forbids `Image.open`, `Image.new`, `fromarray` and font loads at import, but it only runs for `text` and `screens`. If `screens` ever imports `artpack` (build 2), the pinned import set at test_ui_screens.py:198-205 changes.
  - A module-level cycle is avoided if `artpack` imports only `viz`. `scenes.py` imports `viz` at its top (scenes.py:12) and `viz` imports `scenes` only inside functions (ARCHITECTURE.md:39). `scenes` can import `artpack` inside `setup()` or at the top.
- **Updater and the new files.**
  - New tracked files under `timemachine/ui/art` are listed by `git diff --diff-filter=A` (updater.py:616-620). The update refuses with "is already here and the new version adds it" only if that path already exists on disk (`_in_the_way`, :622-628, uses `lexists`). That can only happen if someone rsynced art into the checkout path.
  - Rollback deletes the added files by the `read-tree` then `checkout -f` trick (:566-569).
  - `~/.gizzstream/art` is outside the repo, is never checked out, and the updater never cleans (:560). It survives, as the brief says.

## Assumptions (not verified)

- The archive collection strings on a box equal the table keys. The shipped bands already rely on that, so it holds in practice. Linux is case-sensitive.
- Cold `pack_for` time on a Pi. Nothing in the package measures it. The bench only times `frame()` and the ambient picture.
- Pillow exception classes for corrupt files, and `DecompressionBombError`'s base class.
- The built-in PNGs obey the pack's own limits (300 KB, 1024 px) and the frame strips divide evenly by `frames`.

## Open questions (one recommendation each)

1. **Which pack do `roses` and `flash` draw?** Ruling 9 says they read `collection`. The reference uses a fixed band per scene (Roses draws GratefulDead's pack, Flash draws BillyStrings'), whatever the show's band. A pixel test "same frame as the reference at two bands' colors" needs the fixed pack: with Gizzard's pack the gator wallpaper would differ from the reference.
   - Recommendation: keep the reference rule, and let `collection` only drive `dvd`. If you want show-band art, make the show's own pack win only when it has a wallpaper sprite, and run the pixel tests with a collection that has none.
2. **Stencil conversion in build 1.** Only `icon_mask` needs stencils, and it reads the PNG itself. `Pack` converts every stencil and builds nine fade arrays that only the build-2 `Overlay` uses. That is wasted CPU and about 180 KB of memory per stencil.
   - Recommendation: port `convert_stencil` and test it, but have `Pack` skip the fade tables (build 2 builds them lazily), or convert stencils lazily on first access.
3. **Hardening.** Recommendation: catch `Exception` per entry and around `pack_for` and `icon_mask`, log once with the error type, cache None. Also guard `collection` against separators and a leading dot.
4. **Threads.** Scenes can be made on `ui-prebuild`, `ui-app`, the renderer or the record builder at the same time. A lock around `pack_for`'s cache stops double conversion and doubled log lines. Recommendation: one module lock, held during conversion.
5. **`icon_mask`.** Recommendation: cache the result by `(collection, box_w, box_h)` and reuse the pack's problem logging, so `dvd` setup does no repeat I/O and the "converted once, second call does no I/O" test can cover it.
6. **`replace` with an empty owner pack.** Recommendation: honor it literally (stand alone, no built-in art) and log. The reference quietly falls back to the built-in art.
7. **Cache key and recolor sprites.** Recommendation: wallpapers pass the band's own palette and accent from `theme.band(collection)`, not the show's era palette, so `colors: band` and `colors: accent` work and the cache stays one entry per band. The built-in art is unaffected.
8. **`eras` and `cues` shapes** as in section 3. Recommendation: sort or require ascending years; normalize or reject cue words that `cue_for` could never match; concatenate owner cues before `CUES`.
9. **`wallpaper` strictness.** Recommendation: keep `bool()`, document `false` (the brief only says `"wallpaper": false`).
10. **pack.json size cap.** Optional, 64 KB.

## Risks

- Uncaught OverflowError, TypeError or Pillow errors in `pack_for` or `icon_mask` break `Scene.setup()`, so a hand-edited pack.json could stop the `roses`, `flash` or `dvd` scene, or a record.
- First-use decode and conversion on the render or record thread: `flash` and `roses` can be home scenes, so a record or Landing build can pay the cold cost (unmeasured).
- Tests that do not pin HOME can read the real `~/.gizzstream/art` and fail on the Mac only.
- `setup.py` must stay literal or the packaging tests silently stop seeing `package_data`.
- A band with a pack but no wallpaper sprites draws a dots-only sheet: the Gizzard `roses` case if the show's band were used (Q1).
- `test_settings__every_scene_of_the_table_is_accepted_and_nothing_else` (`== 9`) will fail until updated.

## Hand back to the orchestrator (needs a shell)

- `du -sk plans/viz-scenes/design/art` and a per-file byte listing, to confirm 203 KB and that no file is over 300 KB.
- A Pillow loop over the PNGs (use `python -I`): check width and height are at most 1024 and `width % frames == 0` for every sprite entry.
- A timing of cold `pack_for("GratefulDead", ...)` on the Mac, and ideally on the box.
- Hostile-input tests: `"size": 1e999`, `"stencils": 5`, a corrupt PNG, a symlinked PNG, a PNG whose header claims a huge size.

## Sources

- https://pillow.readthedocs.io/en/stable/reference/Image.html. `Image.open` raises FileNotFoundError, UnidentifiedImageError, ValueError and TypeError. `DecompressionBombError` is raised above twice `MAX_IMAGE_PIXELS`. The page does not give its base class or the default limit, so those stay unverified.
- Repo files: gizz_art.py, gizz_viz2.py, SPEC-VIZ.md, settings.py, theme.py, scenes.py, records.py, setup.py, updater.py, test_ui_app.py, test_ui_engine.py, test_ui_screens.py, test_wifi_packaging.py, all under /Users/drayensor/dev/gizzstream (design files in `plans/viz-scenes/design/`).
