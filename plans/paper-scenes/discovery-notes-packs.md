# Discovery notes: paper-scenes, area PACKS (read at e8965d5; nothing was run)

## Brief claims checked
- "`gallery.band_art` calls `artpack.pack_for` with its own `roots` (home, then the built-in ones)": holds, `ui/papermoon/gallery.py:676-678`. It tries `(home,)` alone first, then `(home, BUILTIN_ROOT)`.
- "`artpack.preview(root)` ... does not reach Band art": holds. `preview` only changes lookups with `roots=None` (`ui/artpack.py:128-138`, `:179-181`).
- "which `tools/art_pack.py sheet` uses": holds, `tools/art_pack.py:311`.
- "the sheet would show the art of whoever runs it": holds for a sheet that draws `band_art`. Today's sheet never calls it.
- "`road.Drive(st, stops)`, stops `[((m, d, y), venue line)]`": holds, `ui/papermoon/road.py:316-329`.
- "Stops with no venue read as the same place, and equal neighbors become one": holds, `road.py:325-328`. "The bus never gets anywhere": holds in effect. One stop is repeated as both towns (`:330`, `:455`); the bus still animates.
- "`App._snap.artists` has the bands of every date": holds, `ui/adapters.py:47`, `ui/app.py:285`.
- "`App._venue_of` gives a venue only when it has been read": holds, `app.py:293-296`.
- "`App._ask(iso)` has `ui-player` read one ... once a date (`FACTS_KEPT`)": holds, `app.py:318-321`, `:1092-1106`, `FACTS_KEPT = 2000` at `:50`. One detail is missing from the claim (see Risks).
- Ruling 7, "owner's pack before the built-in one, `replace` keeps the built-in drawings out, unused fields are read and ignored, limits": holds (details in section 1). "Read and fitted only on `ui-prebuild`" is a requirement; today the paper look reads no pack at all.
- Ruling 8, "the bouncing icon still uses the pack": holds for `gallery.Bounce` (`gallery.py:764-765`). `art: false` reaches nothing in the paper look today.
- Ruling 12, "`add`, `check` and `push` do not change": nothing found that forces a change to them.

## CONFLICT to settle before the spec: ruling 12 against older tests
Ruling 12 makes the paper sheet the default, with today's sheet behind `--look now`. Existing tests call `sheet` with no `--look` and assert today's output:
- `test/test_art_packs.py:1389-1411` `test_r12_sheet_first_tile_is_the_stencil_over_its_scene`: tile 0 must equal today's scene with a stencil, byte for byte.
- `test/test_art_packs.py:1414-1425` `test_r12_sheet_band_without_a_pack_is_one_row_of_bare_scenes`: width must be `len(bare)` tiles. For "Nobody" that is 1 (only `dvd` of `overlay.BARE` is in `scenes.GENERAL`, `scenes.py:1520-1523`), while a paper row has Band art and the icon.

Both would fail (by reading, not run). The brief's fork table allows changes only to `test_paper_stage.py` and `test_paper_lists.py`, says "change the new code, not the test", and validation says existing tests pass. No tool change satisfies both. Ruling 12 is explicit, so these two tests need to be on the allowed-change list, listed in REPORT.md. The architect or owner has to decide this.

Related constraint: `:1473-1485` monkeypatches `tool._sheet_row(band)` (one argument) and expects `main(["sheet", ...])` to raise from inside `preview`. If the default path no longer calls `_sheet_row(band)`, this test fails too. That one is avoidable by keeping `_sheet_row` as the per-band entry for both looks.

## 1. `ui/artpack.py`
**API**
- `pack_for(collection, roots=None)` (`:68-82`): `Pack` or None. Holds `_lock`, builds once. Any exception gives None, kept as "no pack".
- `peek(collection, roots=None)` (`:85-97`): `(done, pack)`. Never waits for the lock, reads nothing.
- `inspect(collection, roots)` (`:100-125`): fresh read with a problem list, for `check`.
- `preview(root)` (`:128-138`): sets global `PREVIEW_ROOTS = (root, BUILTIN_ROOT)`, clears the cache on entry and exit.
- `icon_mask(collection, box_w, box_h, roots=None)` (`:151-162`): read-only bool mask or None. Order: owner's icon, owner's stencils, built-in icon, built-in stencils (`:510-523`).
- `Pack` (`:50-58`): `title`, `stencils` (`mask` uint8 (128,160), `scenes`, `file`), `sprites` (entry settings plus `images` RGBA frames, `w`, `h`, `file`). False when both lists are empty.

**Roots, cache, lock**
- `roots=None` means `PREVIEW_ROOTS`, else `(~/.gizzstream/art, BUILTIN_ROOT)`; home is expanded at each call (`:173-184`).
- `_arts[(collection, roots)]` (`:40`, `:267-271`), never evicted; one global `_lock` (`:39`). The roots tuple is part of the key, so `(home,)` and `(home, builtin)` are separate entries that convert the owner's files twice.

**Precedence and `replace`**: roots are read in order; `replace` true in a root's pack.json stops the loop (`:259-264`, `:285`). Owner items come first, at most 8 stencils and 8 sprites (`:377-402`).

**Untrusted limits** (`:29-34`): pack.json 64 KB; image 300 KB and 1024 px a side; 8 items; sprite 48x120. Regular files only, non-blocking open (`:203-224`). PNG only, size checked from the header and again after open (`:227-241`). File names must be a plain `*.png` basename (`:298-302`). Band names with `/`, `\`, control characters or a leading dot are refused (`:176-178`).

**Broken or absent**
- No pack.json: silent None for that root (`:279-280`).
- Unreadable, bad JSON or `pack != 1`: that root is skipped with one log line (`:281-283`); its `replace` then has no effect.
- A bad entry or image is dropped alone, logged once per process without paths (`:187-194`, `:312-318`, `:386-400`).

**Threads**: the module has no thread check; it reads and decodes on whatever thread calls. Today's look keeps that on `ui-prebuild` (`overlay.warm`, `prebuild.py:256`, `:300`; `docs/UI.md:1553-1557`) and the render thread uses `peek`. In the paper look `paper.py` has no `artpack` or `overlay` reference, and `warm_for`/`pre_for` are None (`app.py:268-270`).

## 2. `gallery.py`: Band art and the icon
**Finding the module**: `_artpack()` imports `timemachine.ui.artpack` lazily; on ImportError no art (`:641-647`).

**`band_art(code)`** (`:670-696`), returns `(own, [(mask 0..1, color picture or None)])`:
- `home` is computed itself (`:676`) and `roots` are passed explicitly, so `PREVIEW_ROOTS` is ignored.
- Pass 1, `(home,)`, `own=True`: stencils, then sprites. Pass 2, `(home, BUILTIN_ROOT)`, `own=False`: stencils only (`:685`). First pass with any output wins, cut to 8 (`:694-695`), so 8 stencils leave no room for sprites.
- Stencil: `mask` re-cropped and refitted to 92x74 (`:681-684`, `_fitted` `:658-667`), so `size` has no visible effect; `invert` is already in the mask.
- Sprite: `images[0]` only, skipped under 20x16, scaled by up to 1.6 within 92x70 (`:685-693`). `height`, `colors` and `outline` are already applied to that image by `artpack`.
- Ignored: stencil `scenes`; sprite `scenes`, `count`, `lane`, `speed`, `dir`, `bob`, `gap`, `fps`, `wallpaper`, later `frames`; `title`.
- Owner `replace` pack with nothing usable: pass 2 also stops at it, so `[]`.

**`BandArt(st)`** (`:699-716`): reads `st.v.code`, `st.seed`, `st.ros`, `st.c`. All reading and fitting is in `__init__`, with `far_from_shape(solid(m))` per picture; that is the heavy part. With no art: the record's outline, and `self.count` stays 0 (`:709-713`). `draw(t)` reads no file; `EACH = 11.0` s per picture.

**`Bounce(st)`** (`:754-792`): `ap.icon_mask(st.v.code, 116, 84)` with default roots (home then built-in; `preview` does reach it), refitted to 58x42. No icon: the show's record bounces (`:766-768`, `:834-835`). Reads only in `__init__`.

**Kept**: nothing at module level in `gallery`; each scene holds its arrays, and the packs stay in `artpack._arts`. **Cost on the box** (`plans/paper-engine/design/COSTS.md:87`, `:101`): Band art about 540 ms / 0.6 MB; icon about 20 ms / 0.4 MB (a first pack read comes on top; assumption).

So in the paper look `BandArt` and `Bounce` must be constructed on `ui-prebuild`: constructing them is what reads the pack.

## 3. `tools/art_pack.py`
**Parser** (`:380-399`): `add root collection image [words...]`, `check root`, `sheet root out`, `push root host [--dry-run]`. `--look` goes on `sheeter` (`:392-394`). `main` dispatches at `:434-435` and silences the `artpack` logger (`:419-421`). The docstring is the `--help` epilog (`:382`); its `sheet` line is `:15`. `tools/art_pack.py sheet` is asserted in `add` output (`test_art_packs.py:1064`).

**`_sheet_row(band)`** (`:266-296`): `date` from `SHEET_DATES`; `theme.show_colors`; `scenes.band_scenes(band)`; `overlay.prepare(artpack.pack_for(band))`. Up to 2 scenes per stencil at t=24, one per sprite at t=62, cut to 6, then every `overlay.BARE` scene of the band (`dvd` at its first corner hit, else t=5). Drawn with `viz.to_panel(screens.scene_frame(viz.make_scene(...)))`.

**`sheet(root, out_path)`** (`:299-324`): expands `root`; `band_folders` (`:216-226`); rows built inside `with artpack.preview(root)`; pastes with `GAP = 4`, doubles with NEAREST, saves; `cannot write` on OSError. A band without a row width breaks `max(len(row))` only if every row is empty (`:313`).

**Imports**: module level `argparse, json, logging, os, shlex, subprocess, sys` (`:29-35`), repo root put on `sys.path` (`:37-39`). Inside functions: numpy, PIL (`:53-54`, `:95-96`); PIL `:150`; `artpack` `:152`, `:219`, `:235`; `artpack, overlay, scenes, screens, theme, viz` `:268`; PIL, `artpack, viz` `:302-304`. The docstring promises `timemachine` is imported only inside functions (`:27`).

**Leading Band art and the icon to `root`, from outside `papermoon/`**
- Icon: already covered by `preview(root)`.
- Band art: inside `preview`, the tool temporarily replaces `artpack.pack_for` (restored in `finally`). `band_art` looks the attribute up at call time (`ap.pack_for`, `:678`). The wrapper swaps only the home entry, `os.path.expanduser(os.path.join("~", ".gizzstream", "art"))`, for `root` in an explicit `roots`, and passes `None` through. That gives `(root,)` then `(root, BUILTIN_ROOT)`, so own-pack sprites and `replace` behave as on a box.
- Do not just ignore the passed roots: both passes would then include built-ins, `own` would be True for them, and built-in sprites would show (against OV-40).
- Setting `HOME` does not work: `root` is not laid out as `.gizzstream/art`.
- `test_art_packs.py:1452-1470` spies on `_read_root`: every folder read must be under `root` or built-in, the first being `root/<band>`. The wrapper meets this.

**Drawing a paper tile** (from the code, not tried): `st = night.Night(night.View(band=theme.band(band)[0], code=band, date=date))` (`night.py:22-31`, `:109-128`); `program.make("art" | "bounce", st).draw(t)`; `core.panel(rgb)` gives the Pillow picture (`core.py:192-194`). Owner gels come from `looks.set_own` (`push.py:35`), fed by `ui.json` in the home folder, so the tool should not load them.

## 4. `road.Drive(st, stops)`
- Entry: `program.make("drive", st, stops)`; empty or None stops become `[(st.v.date, st.v.venue)]` (`program.py:117-120`). A direct `Drive(st, [])` divides by zero (`road.py:344-345`).
- Stops: each venue through `places.read(v)` (None and "" give empty hall and town). A stop is dropped when `(hall, town)` equals the previous kept one (consecutive only). Cut to the first 4 **after** that (`:325-329`). So of this show plus 7 dates, at most 4 distinct places are used.
- `n = max(2, len(stops))`; with one stop it is both legs (`:330`).
- Per stop: land from `places.read(...)["where"]` (`:344-347`), a building from the venue (`:399`), a sign with town (else hall) and month and day, no year; no sign with neither (`:453-458`). The date must be an `(m, d, y)` tuple; a string leaves the day off.
- The first stop gets no special treatment. Keeping this show in although it has no venue is just passing it first with "".
- Stops are fixed at construction; later venues change nothing until another `Drive` is made.
- Cost: everything is built in `__init__` (sky, bus at 9 leans, 8 wheels, 4 sliding sheets whose width grows with `n`, pole, clouds, road; `:322-342`). About 1.1 s and 14.8 MB on the box (`COSTS.md:91`).
- **What ruling 9 hands it**: `[(tuple(view.date), venue of this show)] + [((m, d, y), self._venue_of(iso)) for each of the next 7 ISO dates whose self._snap.artists[iso] contains the show's collection, if the venue is non-empty]`. The ISO to tuple conversion exists at `menus.py:278`. `View.date` is `(month, day, year)` (`screens.py:53`).

## 5. `art: false` and Visuals today, and what ruling 8 needs
**`art`**: `settings.load` (`settings.py:195`), `apply` calls `overlay.set_enabled` (`:222-226`, called at `app.py:1381-1382`). Today's look: no stencils or parades (`overlay.py:104`, `:78`); wallpapers and the `dvd` icon still use packs (`docs/UI.md:1559-1561`). Paper look: nothing reads `settings.art` or `overlay.enabled()`.

**Visuals**: `Controller.visuals` (`states.py:191`) gates the art (`:431`, `:1088`, `:1304`, `:1311`); the menu row toggles it and emits `visuals` (`:1901-1903`); `_do_visuals` sets `self.settings.visuals` and saves (`app.py:1046-1049`). The paper drawing side gets only `lambda: self.settings.visuals` (`app.py:264-265`, `paper.py:1239-1241`), used solely to gate the rose (`paper.py:958-959`). Today's drawing code gets no visuals flag; the Controller just never enters the art.

**Ruling 8 needs two filters, both on the choice function `app.py` hands over (from `settings.art`)**
1. List: `program.order(code, seed, own, art=settings.art)` removes `art`, after mapping old names such as `roses` and `flash` through `known` (`program.py:124-136`). A list of only `art` becomes `["rose"]`.
2. Cues: `order` does not touch cues. `scene_for` takes `cue(title, own_cues)` even when the scene is not in `names` (`program.py:154-158`). Drop owner rows with `program.known([scene]) == ["art"]` before passing them. Dropping the rows (not the answer) lets a later row or a built-in one win. Built-in `CUES` and `DEEP` never name `art` (`:59-83`).
- Removing `art` also changes which two scenes can open the show and the deal order. That is `program`'s own behavior.
- `Bounce` needs nothing.

## Docs that go stale (`docs/UI.md`)
`:1495-1561` (art packs: four uses, "Where it is made", `art`), `:1580-1581` (`sheet`), `:1049` (`art` row in the settings table).

## Risks and traps
1. The test conflict above.
2. **Venue is per date, not per band.** `_do_facts` uses `archive.venue(iso)` (`app.py:1095`), the first tape of the date whatever its artist (`adapters.py:240-246`, `Archivary.py:2096-2107`). On a date several chosen bands played, the drive can show another band's hall, this show's included through `_facts`. Single-band setups are unaffected. The brief does not mention this; the architect should list it as a known limit or a default.
3. **A date may never be re-asked**: the `FACTS_KEPT` clear (`app.py:1099-1102`) leaves `_asked` alone (cleared only on a new snapshot, `:414`). After 2,000 dates, `_ask` for a dropped date does nothing. "One at a time, wait for it" logic must not stall on this. Also a failed `facts` job posts nothing (`app.py:718-721`), and a venue can be "" after a successful read.
4. `_ask` puts straight on `ui-player`'s FIFO `work` queue. "Only when `ui-player` has nothing else to do" needs its own gate; queueing seven at once would delay a later command.
5. Constructing `BandArt`, `Bounce` or `Drive` anywhere but `ui-prebuild` reads files or costs a second on that thread. `artpack._lock` is held for a whole build, so any blocking `pack_for`/`icon_mask` elsewhere waits behind it.
6. Packs are cached until restart, and a `Night` holds no art, so scenes remade for the same show reuse the cached pack.
7. `band_art` and `Bounce` swallow nothing themselves beyond `artpack`'s guards. A failure in fitting raises out of the constructor, which ruling 10's "cannot be made" must catch.
8. `overlay.warm`/`set_enabled` belong to today's look. Do not reuse `overlay.enabled()` as the paper switch without noting that its contract is "stencils and parades" (`overlay.py:82-90`).
