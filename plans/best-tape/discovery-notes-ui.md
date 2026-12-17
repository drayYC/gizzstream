## Brief claims checked

Mason prep: no bootstrap was in context, so I used the adhoc route. I read docs/ARCHITECTURE.md (Startup, Module dependencies, Threads and locks, New UI engine) and the docs/UI.md headers. Everything below was read at main 811c629.

| Claim | Code now | Verdict |
|---|---|---|
| The gizz UI plays `tapes[0]`; `_do_play :569`, `_pick` | `_do_play` is at `ui/app.py:569`. `_pick` is at `:590-597`. | holds, with detail: `tapes[0]` is only the default. See item 1. |
| `adapters.venue :189` calls `best_tape(date, resort=False)` | `ui/adapters.py:189-195`. It calls `self.archive.best_tape(date, resort=False)` and returns `tape.venue()`. `:191` is the call. | holds |
| `best_tape(date, resort=False)` is `tapes[0]` | `Archivary.py:1732-1743` (IA version). | holds |
| `clean_track` is at `text.py:146` (GZ-D-015) | `ui/text.py:146-162`. | holds |
| `screens.tape_list :724` draws `RowView(src, rest)` from `text.tape_row` | `screens.py:724-728`. Row 726 is `RowView(src, rest) for src, rest in map(tape_row, identifiers)`. Then `RowView("Back","Keep the current tape",kind="back")`. | holds |
| `text.tape_row :165` | `text.py:165-171`. | holds |
| `SOURCES :11`: sbd, aud, mtx, matrix, fm | `text.py:11`: `{"sbd":"SOUNDBOARD","aud":"AUDIENCE","mtx":"MATRIX","matrix":"MATRIX","fm":"FM BROADCAST"}`. | holds. The FM label is "FM BROADCAST"; ruling 4 says `FM`. |
| `main_menu :586`: three 37 px rows, League Gothic 24 name, Inter 11 value | `screens.py:586-611`. Rows are at `y = 16 + r*37` and the bar is `(0,y,W-4,y+35)`, so 36 px drawn on a 37 px pitch. The name is `DISPLAY(24)`, anchor "ls", at `(7, y+22)`. The value is `TEXT(11,"Medium")`, drawn by `_put` at `(8, y+22)`, default top-left anchor, width limit `W-20 = 140`. | holds. The pitch is 37 but the highlight bar is 36 px. |
| Playing chips at `screens.py:195` | `:195`: `tags = [t for t,on in (("SBD", s.sbd), ("FLAC", s.flac)) if on]`. They are drawn at `:197-198` with `text.chip(d, x, 110, tag, acc)`. | holds |
| `_do_play` sets the chips | `app.py:578-579`: `sbd = bool(tape.stream_only())` and `flac = "Flac" in (getattr(tape,"format",None) or ())`. Both are read under `archive_lock` before `insert_tape`. | holds |
| FLAC is shown on the jack and misses `24bit Flac` | `"Flac" in tape.format` tests membership in a list, so `"24bit Flac"` never matches. It does not depend on the output. `adapter.is_sonos` is known at `:585` but is not used for the chip. | holds |
| `venue` is used for the Dial and for the played tape | The Dial venue comes from `_do_facts` (`app.py:781-791`) via `ArchiveAdapter.venue`, so it is the venue of `tapes[0]`. The Playing venue is `tape.venue()` of the picked tape (`app.py:578`). | holds, and the two can differ. |

## 1. Which tape plays

- **Tape list order.** `ArchiveAdapter.tapes(date)` is `list(archive.tape_dates.get(date, ()))` (`adapters.py:185-187`). It is best first only because `get_tape_dates` sorted it at load. Nothing in `ui/` re-sorts.
- **How the Tapes list gets its tapes.** `app._do_facts` (`app.py:781-791`) runs on ui-player under `archive_lock`. It builds `names = tuple(t.identifier for t in tapes)` and `artists`, then stores `self._facts[iso] = (venue, names)` and `self._artists[iso]`.
  - `FACTS_KEPT` bounds the cache. When it is full, both dicts are cleared.
  - `app.tapes_of(iso)` (`:243-250`) returns `facts[1]`, or `tape1..tapeN` placeholders from the Dial snapshot's count until ui-player has read the date. It calls `self._ask(iso)`, which queues a facts job.
  - `Controller._tapes_at` (`states.py:457-462`) calls `tapes_of`. `_tapes_here` uses `_focus_iso`, which is the playing show's date while playing, paused or ambient, otherwise the Dial's date.
  - `TapeList = namedtuple("iso ids sel left playing")` is at `states.py:104`. It carries only identifier strings.
  - `_post_tapes` (`states.py:819-823`) builds `Static("Tapes", lambda: screens.tape_list(t.ids, t.sel, acc, t.playing))`.
- **Hold Select.** `_hold_select` (`states.py:805`) calls `_open_tapes` (`:808-817`). It returns if fewer than 2 ids. `sel` starts at the playing index if this date is playing, else 0.
  - The hold hint "HOLD: PICK A TAPE" shows when `len(_tapes_here) >= 2` (`:449-450`).
  - The knob moves `sel` through the tapes plus one BACK row (`_tapes_turn :825`).
  - Select on a row calls `_tapes_choose` (`:832-840`). If the row is the playing one it returns to Playing. Otherwise it calls `_start_travel(iso, 0, now, tape=sel)`.
  - `_start_travel` stores `Loading(iso, shownum, started, tape)`. It emits `("play", iso, shownum, row)` (`states.py:615`), which becomes `app._do_play(iso, shownum, made, row)`.
- **`_pick`** (`app.py:590-597`):
  - With `row` set it returns `tapes[row % len(tapes)]`.
  - Otherwise, with more than one artist on the date, it returns the first tape of `artists[shownum % len(artists)]`.
  - Otherwise it returns `tapes[shownum % len(tapes)]`. Random and Dial plays use `shownum` 0, so this is `tapes[0]`.
- **Consequence.** The "best tape first" order exists only in `tape_dates[iso]`. If the score changes in `Archivary.py`, `_pick` and the list follow with no `ui/` change. If `ui/` wants kind or stars in the list, `_do_facts` must carry more than `t.identifier`.
- **`Tape` dataclass** (`states.py:77-89`): `collection date shownum venue titles sbd flac room tapes index`. `app.py:586` builds it as `Tape(artist, date, artists.index(artist), venue, titles, sbd, flac, room, max(1,len(tapes)), tapes.index(tape))`.
- **Trap.** Tests fake `tapes_of` as identifier tuples (for example `test/test_ui_app.py:1979`, `:988-1000`). Many tests depend on `_facts == {iso: (venue, (ids...))}` (`test_ui_app.py:996`). Changing the shape of `_facts` or `tapes_of` breaks them. Adding a parallel dict, as `_artists` does, is the least invasive pattern.

## 2. Tapes list rows

- **`RowView`** (`screens.py:62-71`) is a frozen dataclass: `text, value="", kind="item", collection, palette, scene`. `value` is "main_menu only", a string.
  - Stars cannot ride in the existing string field without drawing.
  - A new optional field, or a separate draw hook in `main_menu`, is the seam.
  - `menus.py` constructs `RowView` positionally (`menus.py:44,65-92`) and `test_ui_menus.py:652` compares `RowView(t, v, k)` by equality. A new field with a default is safe.
- **`main_menu`** (`screens.py:586-611`):
  - The value line is `_put(d, (8, y+22), row.value, TEXT(11,"Medium"), BLACK if on else MUTE, W-20)`. Its colour is BLACK on the selected acc-filled bar and MUTE otherwise.
  - The name sits on the baseline at `y+22`.
  - The value's top is also `y+22`, so the line spans about `y+22` to `y+35`, about 13 px of height.
  - The chevron polygon is at `x W-15..W-9`, `y+12..y+24`. The current-tape dot is `ellipse (W-15,y+9,W-9,y+15)`.
  - The value width limit is 140 px (x 8 to 148).
  - `tape_list` passes `current=playing_index`.
- **Star room.** Five stars at about 9 px each is about 45 px, leaving about 90 px for the count and the identifier rest. That is tight. `fit` ellipsises the rest. The star colour must be BLACK or acc-compatible on the selected bar and MUTE-like otherwise, following the value colour rule.
- **Existing shape drawing.** There is no star or shape helper. `screens.py` draws directly on the 160x128 `ImageDraw` with `d.polygon`, `d.ellipse` and `d.rectangle`: for example the status icon at `:77-84`, chevrons at `:607`, `:648`, `:678`, and the dots at `:609` and `:548-550`. There is no supersampling or antialiasing: it is plain integer polygons on the final panel image, and `viz.to_panel` converts afterwards.
  - Half a star will be a polygon clipped at the mid x, or two half-polygons.
  - The comparison tolerance is `MEAN_LIMIT=2` and `PIXEL_LIMIT=10` pixels (`test/ui_samples.py:26-28`), so reference pixels matter.
  - A new pure helper in `screens.py` (or `text.py`) is the natural place. `text.chip` is the nearest existing "draw a small thing and return the next x" pattern (`text.py:102-108`).
- **`text.tape_row(identifier)`** (`text.py:165-171`) returns `(src, rest)`. `rest` is the identifier tokens after the first one that are not in `SOURCES`, else the whole identifier.
  - Tested at `test_ui_screens.py:297` (`text.tape_row(f"gd77.sbd.{t}")`) and in the S11 table (validation names `tape_row`).
  - The `tape_list(identifiers, sel, acc, playing_index)` signature is used at `states.py:823` and `ui_samples.py:159`.
- **Fonts and colours** come from `theme.DISPLAY/TEXT/LABEL`. `theme.py:55-65` defines them as callables; fonts are loaded lazily, never at import.

## 3. Playing chips

- **View dataclass.** `screens.ShowView` (`:44-59`) has `sbd: bool`, `flac: bool`, `room`, `offline`, `tapes`. `states.Tape` (`:77`) has `sbd` and `flac`. `states._view` (`:657-666`) passes `t.sbd, t.flac` positionally.
- **Chips are drawn** at `screens.py:195-198`, after `_tags_before_offline(d, x, tags, offline_width)`, which drops tags that would collide with the OFFLINE chip (`:136-140`).
- **Adding MTX.** There is no `mtx` field.
  - Options are a new `ShowView`/`Tape` field, or replacing the two bools with a tag. Both `ShowView` and `Tape` are constructed positionally in places, so adding a defaulted field at the end is safest.
  - `prebuild.py:53` builds a text-frame cache key from `view.sbd` and `view.flac`. A new chip field must be added there, or a pre-built Playing frame will reuse a stale chip.
  - `ui_samples.py` and `test_ui_screens.py`'s `ShowView` samples (GD sbd=True, KG flac=True, PH flac=True) feed references S06a, S06b, S06c. Chip changes mean updating references.
- **Knowing Sonos sent FLAC.**
  - `sonos.show_urls(tape, fetch=...)` (`sonos.py:275-304`) returns `(tracks, urls)`. The decision is the local `use_lossless`, which is not returned or stored. The only evidence is the URLs: lossless ones end in a lossless extension, and `_mime_type(url)` maps to `audio/flac`.
  - `SonosPlayer.insert_tape` (`:801-833`) calls `show_urls`, then builds `_Show(source, tracks, urls)` and stores it as `self._show`. `show.urls` is private-ish and there is no public flag. Another agent maps the player-start sequence in `sonos.py`.
  - `PlayerAdapter` (`adapters.py:201-249`) has `is_sonos` and `insert_tape` only. It exposes no lossless fact.
  - In `_do_play` the order is: archive reads under the lock, then `adapter.insert_tape(tape)` (`:580`), then the `Tape` is built (`:586`). So the post-insert state is available before the chip value is set.
  - Seams: a public property on `SonosPlayer`, or `show_urls` returning or recording the choice, with `PlayerAdapter` proxying it. The jack always reports false. `sonos.py` limits in the brief say "DIDL title and nothing else", so reaching in via `adapters.py` is the in-bounds seam.

## 4. Text cleaning and import rules

- **`clean_track(title, n)`** (`text.py:146-162`): `one_line`, then `_without_urls` (`_URL` regex), `_without_extensions` (by hand, for linear time), then `_PREFIX.match` (file-name prefix), then `_NUMBER`, then capitalise if the prefix left all-lowercase, then `Track n` if empty or in `_NAMELESS`.
  - The deferred "file-code-only title" case: `gd1977-05-08.mp3` becomes `gd1977-05-08` after the extension is cut. `_PREFIX` requires a `t<digits>` token, so it does not match. A bare date-coded name falls through.
  - Test table: `test_ui_screens.py:339-385`, 29 cases (validation `CASES["clean_track"]: 29`, `tools`/`plans/ui-screens/validation/v1-...:46`). There is a time bound test too. The `"prefix-is-the-whole-title"` case (`gd1977-05-08d1t02.flac` becomes `Track 7`) shows how that case is already handled.
- **Callers of `clean_track`** (all draw time, per frame, in `ui/`):
  - `screens.py:172, 269, 391` (Playing, Ambient title, strip). `:17` imports it from `text`.
  - `prebuild.py:53` as `screens.clean_track(...)` for the frame cache key.
  - `ui_samples`/tests call `text.clean_track`.
  - Titles are stored raw in `Tape.titles` (`app.py:577`: `tuple(t.title for t in tape.tracks())`). Cleaning happens when drawing, with `n` the 1-based position, not at `_do_play`. The Sonos queue gets raw `track.title` (`sonos.py:769, 774`).
- **Venue path.** `adapters.ArchiveAdapter.venue` (`:189-195`) swallows exceptions and returns `""`. The screens show `one_line(s.venue) or "Venue unknown"` (`screens.py:166`, `:352`; the latter wraps to 2 lines).
  - There is no venue cleaning in `ui/` today.
  - A venue cleaner could go in `ArchiveAdapter.venue`, in `_do_play`'s `tape.venue()`, or in `Archivary` (ruling 7 places the venue logic in `showdata` and `Archivary.py`).
  - Two venue sources exist: `_do_facts` (Dial, best tape) and `_do_play` (the picked tape). Both need the same cleaned/chosen date venue for consistency. `app.lookup` returns `facts[0]`.
- **Import rule (`import_bound`)**, `test/test_ui_app.py:3538-3632`:
  - Module-level imports in every `ui/*.py` must be stdlib, numpy, PIL, or `timemachine.ui*`. `WIRING_FILES = {"app.py", "adapters.py"}` are exempt.
  - `import_names` maps `from timemachine import showdata` to `timemachine.showdata`, which fails `allowed_anywhere`. So `from timemachine import showdata` at module level in `text.py` is NOT allowed. It would be allowed in `adapters.py` and `app.py`. Function-level imports in `text.py` are not module level (the test only looks at `tree.body`), but `test_ui_screens.py:264` checks stricter.
  - `test_import_light__the_source_imports_only_the_allowed_modules` (`test_ui_screens.py:197-204, 236-265`) uses `ast.walk`, so it also sees function-level imports. `ALLOWED_IMPORTS["text"] == {"re", "unicodedata", "timemachine.ui.theme"}` exactly, and `screens` similarly. So `text.py` cannot import `showdata` at all without editing that expected set, and `docs/ARCHITECTURE.md` "Module dependencies" would need the same change.
  - The brief says `ui/text.py` keeps a thin wrapper around `showdata.clean_track`. Within the current test rules that conflicts with `text.py` staying import-pure. The wrapper must live in `adapters.py`/`app.py`, or the test and doc rules change (a test in `test/` is in the build's paths).
  - `test_not_wired` (`test_ui_screens.py:798-830`) says nothing outside `ui/` imports `screens` or `text`. That fits `showdata` being a separate pure module imported by `Archivary`/`sonos`.
  - Caveat: `screens.py`/`prebuild.py` call `clean_track` at draw time from `text`. If the cleaner moves to `showdata`, and `screens` may not import it, then either `text.clean_track` stays the draw-time entry and delegates (needs the `ALLOWED_IMPORTS` change), or the app cleans titles at `_do_play` and stores cleaned titles in `Tape.titles`. A cleaned title stored there would be cleaned twice, so `clean_track` must be idempotent.

## 5. Reference PNG pipeline

- **`tools/render_screens.py`** is a viewer. All content comes from `test/ui_samples.py`: `samples.SCREENS` (name to zero-arg lambda returning the pre-panel image), `samples.STRIPS`, `samples.render_screen(name)` (`ui_samples.py:252`, `viz.to_panel(SCREENS[name]())`), `REFERENCES = test/reference/ui`, `compare` (`MEAN_LIMIT=2`, `PIXEL_LIMIT=10`).
  - Adding `S08b-tape-list-stars` means adding an entry to `SCREENS` in `test/ui_samples.py` (next to `:159`), then running `python tools/render_screens.py --update-references S08b-tape-list-stars`. That needs raqm, which `render_screens` refuses to update without. The tool itself needs no code change. `tools/render_screens.py` is in the build's paths anyway.
  - The reference file goes to `test/reference/ui/screens/S08b-tape-list-stars.png`.
- **Existing S08.** `ui_samples.py:159`: `"S08-tape-list": lambda: screens.tape_list(TAPES, 2, GD_ACC, playing_index=0)`. `TAPES` is the 9 Dead identifiers (`:113-117`). The reference is `test/reference/ui/screens/S08-tape-list.png`. The `tape_list` signature takes identifiers only, so a change that adds stars changes this call, and S08 may need regenerating if row text changes.
  - One S08b picture holds three rows, so 0, 3.5 and 5 stars need rows scrolled in or selection shifted. The brief wants selected and unselected rows, which probably means two or more pictures (`S08b`, `S08c`) or a name set.
- **Hard-coded counts and name checks that a new reference trips** (all in `test/`):
  - `test_ui_screens.py:488-492` `SCREEN_NAMES`, and `:526-529` which asserts `len == 58`. `:1765` and `:1788-1793` say 58 screens, 6 strips, a table of 64 lines, and "64 pictures, 0 fail". All need bumping.
  - `:532-539` requires the reference folder to hold exactly the `SCREEN_NAMES` files and `ui_samples.SCREENS` to equal them.
  - `:562-565`: every name must appear in a docstring in `screens.py`. Put `S08b-tape-list-stars` in the `tape_list` or `main_menu` docstring.
  - `docs/UI.md:253` has the table row (`Tapes of a date | tape_list | S08-tape-list`). Check whether a test reads UI.md for names (`:1788` line is on tool stdout; I did not find a UI.md name test, but the validation script `plans/ui-screens/validation/v1-ui-screens-tests-pass.py:46` pins `CASES = {"screen_parity": 46, ...}` counts, which are historical plan files, not run by the suite).
  - `STRIP_SHAPES` stays at 6.
  - The `README`/docs in `docs/UI.md` "Update a reference" (`:318-330`) describe the command to use.
- **Trap.** Screen parity runs per name (`test_screen_parity`, `:571-575`) and needs raqm (`need_raqm`). On a Mac without raqm those tests skip, so regenerating references needs raqm.

## Open questions and risks

1. The thin `ui/text.py` wrapper (ruling 8) cannot import `showdata` under the current `ALLOWED_IMPORTS`/`import_bound` tests. This needs a decision: relax the `text` expected set, or clean at the wiring layer.
2. Screens need per-tape stars, review counts and kind. `tapes_of` and `TapeList.ids` carry only identifier strings, so a new data path from `_do_facts` into `tape_list` is needed, plus a placeholder form for rows before ui-player has read the date.
3. Sonos "really sent FLAC" has no public signal today (`use_lossless` is local to `show_urls`). `app._do_play` sets the chips before building `Tape`, so this seam sits between `sonos.py` and `adapters.PlayerAdapter`.
4. The Dial venue (`tapes[0]`) and the Playing venue (picked tape) can differ today. Ruling 7 wants the date venue to be a chosen date-level value.
5. Adding an `mtx`/kind field to `ShowView` or `Tape` must also update the `prebuild.py:53` cache key.

Files referenced (absolute):
- /Users/drayensor/dev/gizzstream/timemachine/ui/app.py
- /Users/drayensor/dev/gizzstream/timemachine/ui/states.py
- /Users/drayensor/dev/gizzstream/timemachine/ui/screens.py
- /Users/drayensor/dev/gizzstream/timemachine/ui/text.py
- /Users/drayensor/dev/gizzstream/timemachine/ui/adapters.py
- /Users/drayensor/dev/gizzstream/timemachine/ui/prebuild.py
- /Users/drayensor/dev/gizzstream/timemachine/sonos.py
- /Users/drayensor/dev/gizzstream/timemachine/Archivary.py
- /Users/drayensor/dev/gizzstream/test/ui_samples.py
- /Users/drayensor/dev/gizzstream/test/test_ui_screens.py
- /Users/drayensor/dev/gizzstream/test/test_ui_app.py
- /Users/drayensor/dev/gizzstream/tools/render_screens.py
- /Users/drayensor/dev/gizzstream/docs/UI.md
- /Users/drayensor/dev/gizzstream/docs/ARCHITECTURE.md
