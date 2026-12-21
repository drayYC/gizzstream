# Discovery notes: artists-fixes, Collecting screen end to end

Read-only. I read the brief, `docs/CONTEXT.md`, and the relevant code and tests. I did not read `docs/ARCHITECTURE.md` in full, and I read only `docs/UI.md` lines 608-652 (crossfade, fps tiers, what is pushed). The UI.md table rows at `:403`, `:573`, `:786-787` were seen only as grep hits. Nothing was run. I have no shell here.

## Brief claims checked

| Claim | Verdict |
|---|---|
| `Controller.on_collecting` at `ui/states.py:293` posts `anim.Collecting(collections, done, count)`. | holds (`states.py:293-297`) |
| `Collecting` at `anim.py:830` pushes only a 22x22 box at `3 + done*min(19, 150//n)`. | holds (`anim.py:829-844`, box `(3+done*step, 103, 22, 22)`) |
| `screens.collecting` at `screens.py:581` draws a 16 px mini record per band, `step = min(19, 150//n)`. | holds (`screens.py:605-614`) |
| "fine up to 7 bands (the reference `S03-collecting` has the current 8-band style)". | differs. `S03-collecting` is `screens.collecting(ALL, 6, 0.8, 23412)` (`test/ui_samples.py:146`). `ALL = list(BANDS)` (`ui_samples.py:98`) has 8 entries (`theme.py:78-123`). The step there is `min(19, 150//8) = 18`, not 19. 19 px holds only for n <= 7 (150//7 = 21 caps at 19). 150//n >= 18 up to n = 8. |
| "The counter reads `done+1/n` and the name sits at y 72." | holds (`screens.py:591`, `:603`). The count is at `(4, 66)` with an `ls` anchor. "First time only" is at y 88. Records are at cy = 114 (`:607`). |
| "The loader calls `progress(done, total, count)` once per collection, AFTER `load_current_tapes` returns (`:2096`, `:2114`)." | holds. `GDArchive.load_tapes` is at `Archivary.py:2085`. Calls are at `:2097` (empty collection) and `:2115`. |
| "A collection not on the card is downloaded year by year (`get_all_tapes` `:918`, `_get_chunk` `:1085`)". | differs. `get_all_tapes` (`:918`) pages through `_get_piece` (`:1047`), one date window of up to `count=10000` records per request (`:865`), then `store_metadata` (`:230`). `_get_chunk` is used only by `get_tapes` / `_get_tapes_year` (`:1010-1045`), not by the load path. There are no per-year chunks for a performer or a decade-split collection, so "per year" progress is not available. Per-page (per `_get_piece`) is the natural unit. |
| "`App._receive` (`app.py:369`) passes each `collecting` message to the Controller." | holds (`app.py:369-370`). It passes `self.collections`, the chosen list (`app.py:204`, `:524`). |
| `Renderer._post` at `render.py:408`, `_fades` at `:471`, `FADE_BLENDS = 3` at `:33`, `_draw_blend` at `:651`, `_push` at `:777`. | line numbers moved: `_draw_blend` is at `:648`. The rest hold. |
| "Collecting to Collecting is not crossfaded (same type)." | holds. `_fades` checks `type(request) is not type(self._request)` (`render.py:473-476`). |
| "Likely cause: the loader thread starves the render thread (GIL) ... so the 2/4 blend stays up". | partly differs, see item 2. When the render thread runs again, `_fade_step` sees `n >= FADE_BLENDS` and clears the fade (`:638-640`). The ghost can therefore last only as long as the render thread is blocked. A Collecting post during the fade also replaces it (see item 2). |

## 1. Drawing

### `screens.collecting(collections, done, rot, count)` (`screens.py:581-615`)

- It draws a 160x128 black frame.
- `n = len(collections)`. `done` is clamped to `0..n-1`, or 0 when n is 0 (`:590`).
- The counter string is `f"{done+1}/{n}"`, or `"0/0"` when n is 0. The label "COLLECTING SHOWS" is at `(5, 1)`, cut to fit before the counter. The counter is right-aligned at `(W-5, 1)`.
- The count is drawn only if `count is not None`. It is `f"{int(count):,}"`, or `""` if it cannot be converted. It is drawn at `(4, 66)` with an `ls` anchor, in the first size of `(54, 46, 38, 30)` that fits `W-10`.
- The band name is `band(collections[done])[0]` at `(5, 72)`, `TEXT(14)`, width `W-10`.
- "First time only" is at `(5, 88)`, `TEXT(12, Medium)`, MUTE.
- Records: `step = min(19, 150//n)`, centre `(14 + i*step, 114)`.
  - `i <= done`: `mini_record(c, rot if i == done else 0)` pasted at `(cx-8, cy-8)`. For the current record only, an INK ellipse `(cx-11, cy-11, cx+10, cy+10)` is drawn.
  - `i > done`: a FAINT ring `(cx-8, cy-8, cx+7, cy+7)`.
- Cost: every frame re-composes `mini_record` for all done bands. `records.mini_record` (`records.py:76`) calls `record()`, which rotates a 200x200 texture, applies a LANCZOS resize and does numpy work (`records.py:48-73`). The textures are cached per collection by `art()` (`records.py:18-35`). The first use of each band runs `viz.texture`, which is a scene render.

### `anim.Collecting` (`anim.py:816-844`)

- It is a frozen dataclass with fields `collections: tuple, done: int, count: object = None`. `name = "Collecting"` and `after = None` are class attributes, not fields.
- It declares no `crossfades`, `moves_tier`, `keeps`, `replaces_follow_up` or `waits_for`, so the defaults apply: it crossfades and moves the tier.
- `start(shared)` returns `_CollectingRun(self, box)`. With n = 0, box is None and length is 1. Otherwise the box is `(3 + done*min(19,150//n), 103, 22, 22)`, with `done` clamped, and length is None.
- `_CollectingRun`: rate 20.0. `frame(i)` draws `screens.collecting(..., (i % TURN) * STEP, count)` and returns `Frame(image, (box,))`. With no box it returns `Frame(image, ROWS)`.
- The angle starts at 0 for every post. The run has no `continues`. It does not read or write `shared[ANGLE]` or `shared[BASE]`, and it is not a `_TurningRun`. Contrast `Boot` and `Spin` (`anim.py:191-216`, `:295-323`).
- Equality is the dataclass equality of the three fields. `test_ui_app.py:380` asserts `rig.last == Collecting(("GratefulDead","Phish"), 1, 40)`. Any new field breaks that unless it has a default that keeps equality.
- The renderer's type rule is `type(request) is type(self._request)`, so subclasses or new classes would crossfade.
- The box covers x from `cx-11` to `cx+10`, which is the INK ellipse and the 16 px record, and y 103 to 124. It does not cover the counter (y 1), the count (y 66), the name (y 72), or any neighbour. At 5 px spacing a neighbour is cut by the box edge, as the brief says.
- The box is always `(3 + done*step, ...)`, so with a sliding window the box x must be computed from the window position, not from `done`. `test_ui_render.py:315` pins `panel_rect` for exactly `(3, 103, 22, 22)`, and `box_of()` at `:2093` hard-codes the formula.

### What an incremental pushed box must cover for a 7-record window with `+N`

- The turning record's box, at its window slot. The old slot too, if the same run moves the current record.
- The counter `done+1/n` and the count digits, when they change. The first frame of any new request is pushed as ROWS (changed rows), so a new post already covers those. A per-request run that steps records inside one run must push its own changed boxes: the old and new current record, the counter, the count, the name rows, and the `+N` labels on either side.
- The `+N` labels change when the window slides. A slide moves every record in the window, so the push is the whole record row, about y 103-125 across the width.

Layout constraint, from my arithmetic and not tested: with centre x = `14 + i*19`, a window of 7 spans x 6 to 136. That leaves 24 px on the right for `+N` and only 6 px on the left. The left label needs the window shifted right, or a label placed above or below the row. Below the row there is no room: records end at y 122 and the panel ends at 128. The counter row at y 1 and the "First time only" line at y 88-100 are free zones.

## 2. Renderer (`ui/render.py`)

- `post()` (`:302`) writes one slot `(request, knob, posted)` under the lock. The newest post wins: unread ones are overwritten (`:312`).
- `step()` (`:372`) does `_take`, `_apply`, `_apply_hold`, `_advance`. `_apply` calls `_post` (`:408`).
- `_post`:
  1. `_defer` (`:419`) returns False for Collecting. `_align_wait` needs a `Spin`.
  2. `fade_from = self._picture()` if `not knob and self._fades(request)`.
  3. `_begin(...)`.
- `_fades` (`:471`): the request's `crossfades` is true (default), a request and an image exist, `_drawn`, and the type differs.
- Requests with `crossfades = False` (`anim.py:504`, `:626`, `:737`, `:805`) are `Landing`, `Opening`, `Closing` and `ShutDown`. I only read `ShutDown` at `:805`; the other three I confirmed through the `crossfades = False` grep hits (the `moves_tier` hits at the same lines) and UI.md `:616-618`, not by reading each class. `knob=True` also skips the fade. So does `wake()` (`_wake_up`, `:491-495`, never crossfaded) and a hand-over (`_begin` with no `fade_from`).
- Boot to Collecting: `_begin(fade_from=old)` calls `_start_fade` (`:560`). It renders `run.frame(0)` once, immediately, which on the render thread includes `art()` for each done band, and creates `_Fade(old, new, clock())`. `_t0` is set to `fade.end()`, which is 3/20 s = 0.15 s later.
- `_fade_step` (`:634`) draws blend n if `now >= fade.due`. `_draw_blend` (`:648`) uses `Image.blend(old, new, (n+1)/4)` and a whole-picture push. When `n >= 3` the fade ends and the request's own frame 0 follows, which `_push` pushes as ROWS, so the panel is corrected.
- A newer Collecting post arriving mid-fade:
  - `_fades` is false, because `self._request` is already a `Collecting`.
  - `_begin` clears `_fade` and `_first` (`:534`). The new run's frame 0 is pushed as ROWS (`first = self._last < 0`, `:676`, `:785`). That diffs against `self._display.shown` and repairs the panel, so no ghost remains.
  - The pending slot logic has no queue: unread posts are overwritten.
- A post of a different kind mid-fade fades from the blend now on the panel (`test_ui_render.py:2702`, a test of this existing behaviour).
- If the renderer thread stalls mid-fade: the blend on the panel stays until the thread runs again. After a stall of 0.15 s or more, the next `step()` sees `n >= FADE_BLENDS`, ends the fade, and draws frame 0. A ghost therefore needs a stall of seconds. It cannot be explained by a stall shorter than a frame or two.
- Hypotheses for the stall (nothing was measured):
  - A C-level `json.load`/`json.loads` of a big id file holds the GIL for the whole call. In `load_current_tapes` this is `Archivary.py:2072`, one call per period file, plus `count_id_dir` `:145` and `store_metadata` `:241`.
  - The render thread's own first-frame cost: `_start_fade` and `frame(0)` build `art()` textures.
- Making a Collecting animation step one record per 0.15 s across successive posts needs handed-over state. `_begin` gives a new run only `shared`, which holds `SHOWN`, `LAST`, `POSTED`, `PICTURE` for one `start()` call (`:541-542`, `:557-558`). Keys not named in `anim.SCENES` survive between requests, as `ANGLE`, `BASE` and the `"spin"` cache do. So a run can read the previous Collecting's shown index from `shared[SHOWN]` (the request whose run was going) or from a custom shared key. A `continues = True` run keeps the old clock (`_begin`, `:548-549`). Time-based stepping, `floor(elapsed/0.15)`, is robust to skipped frames. Counting frames is not.
- fps tiers: `TIERS = (20, 15, 10)` (`:38`). Down at an average above 0.035 s (to 15) or 0.055 s (to 10) over a 2 s window. Up after 5 s at or below 0.030 or 0.050 (`:39-44`, `:99-121`). The tier belongs to the animation name ("Collecting", `_held`). Collecting has the default `moves_tier = True`, and the crossfade frames add no samples. A frame costs draw plus push, so the all-done-records redraw at 26 bands counts toward the tier.
- Restart of the record's angle: every Collecting post begins a new run at frame 0, so the record jumps back to angle 0 on each post. Per-chunk progress posts (several per second) would visibly jerk it. This is the cheapest candidate for "the record stops turning". It is a hypothesis; I did not run it.

## 3. Loader progress

Call path:

- `app.py:520` `_load()` runs on thread `ui-loader`, started by `App`. It calls `self._load_archive(lambda done, total, count: self._post(("collecting", done, count)))`. This is `default_archive` (`app.py:1184-1202`), which builds `Archivary.Archivary(..., date_range=(start, now.year), progress=progress)`.
- `Archivary.__init__` (`Archivary.py:296-343`) creates, in this order: the Phish archive (`:324-329`), the Local archive, the IA `GDArchive(..., progress=progress)` (`:335-343`), then Plex. Only the IA archive gets `progress`.
- `GDArchive.__init__` (`:1932-1936`) calls `load_archive`, then `load_tapes(reload_ids, with_latest, progress)` (`:1938-1939`), then `get_tape_dates` (`:1943`).
- `load_tapes` (`:2085-2119`) loops `for done, meta_path in enumerate(self.idpath, 1)`:
  - `recover_id_dir`
  - `load_current_tapes` (`:2019-2083`). If the folder has no `.json` files (or `reload_ids`) it calls `self.downloader.get_all_tapes(meta_path, date_range=self.date_range)` (`:2044`), then `write_marker` when fresh (`:2047-2048`). It then `json.load`s each period file, `_wanted`-filters it, and filters by collection.
  - `progress(done, len(self.idpath), len(all_loaded_tapes))` after each collection, including empty ones (`:2097`, `:2115`).
  - After the loop come `GDTape(...)` for every record (`:2118`), then `get_tape_dates` (`:1943`, `date_order` `:1946-1961`, `rank_gd_tapes`, `place_of`). None of this reports progress. The screen therefore sits on its last Collecting picture, "N/N" after clamping, while all tapes are built and ranked.
- `IATapeDownloader.get_all_tapes` (`:918-991`): `_get_piece` (`:1047-1083`) runs `requests.get(self.api, ...)` with up to 5 retries and sleeps of `5*n_tries` s (`:1067-1076`). After each page `store_metadata` (`:230-262`) reads the existing period file, merges, and rewrites it with `json.dump(..., indent=2)`.
- Threads or processes: none. The load is a plain sequential loop on `ui-loader`. There is no `ThreadPool`, `ProcessPool`, `multiprocessing`, `setswitchinterval` or `os.nice` anywhere in the source (grep over `*.py` hit only tests).
- `progress` has the signature `(done, total, count)`. `done` is 1-based completed collections, and the screen treats it as the 0-based index of the band now loading (`screens.py:590`). Callers and pins: `test_ui_app.py:3537-3546` (`calls == [(1,3,2),(2,3,2),(3,3,4)]`, and the classic path passes none), `test_ui_app.py:1311` and `test_best_tape_app.py:243` (fake loaders call `progress(1, 1, 2)`).
- No progress is posted before band 1 finishes, so band 1 is never shown as "loading", and Boot "Loading shows" stays up for the whole first band. Ruling 9b ("the band's name shows from the moment its download starts") needs a new start-of-band call, and S03c (band 1) is only reachable that way.
- Mismatch with ALL BANDS (26 entries in `metadata/artists.json`, Phish is one of them, a phish.in entry):
  - `App.collections` includes Phish, so n = 26. `progress` counts `self.idpath`, which holds IA collections only, so total = 25.
  - Phish is loaded earlier with no progress (`Archivary.py:324-329`).
  - After Phish's slot (the third entry, assuming the chosen order follows the file; I did not check how COLLECTIONS is built), `done` indexes the wrong band: the name shown is the band after the one actually loading. The counter tops out at 26/26 only because `done` is clamped. Local_ and Plex_ collections cause the same drift.
- The startup wait: `DIAL_WAIT = 3.0` (`states.py:47`). `on_loaded` (`:299-318`) holds the Loading or Collecting screen up to 3 s, until the saved date's facts are read (`on_facts` `:1605-1610`, `_step_hold` `:341-344`). `test_fix_pack.py:836` and `:2040` cover this. The Controller ignores `on_collecting` once the state is not boot, loading or collecting (`states.py:294`).
- Others who pass or receive progress: only the `ui-loader` path above. The id refresh (`refresh_ids` `:470`, `ui-refresh` thread in `app.py:578-589`) and the updater run after the "loaded" post and pass no progress. The classic screen passes none (`livemusic.py:1174`). Phish (`PhishinArchive` `:1198-1210`), Local (`:1435`, `:1446`) and Plex have their own `load_tapes` without a `progress` parameter. I did not read their bodies.

## 4. Freeze

Evidence (read from the code):

- A single loader thread. No switch interval or priority is set.
- C-level `json.load`/`loads` calls hold the GIL for the whole parse, at `Archivary.py:145`, `:241`, `:2072`, `:2078`. Per page, `store_metadata` re-reads and re-writes a whole period file. A decade file for Dead is large.
- The writes use `json.dump(..., indent=2)` (`:254`). With `indent` the encoder is the pure-Python one, which can switch threads. This is my belief about CPython and I did not verify it.
- The post-loop `GDTape(...)` and `date_order` work (`:2118`, `:1943`, `:1957`) is Python bytecode, which switches normally at the default 5 ms interval, but it runs while the screen shows N/N.
- Burst behaviour: a collection not on the card downloads inside the call before its progress post, and cached ones finish quickly after. The app inbox is drained in one round of up to 200 messages (`INBOX_ROUND`, `app.py:49`, `:354`). Each message is a `Collecting` post, and the renderer keeps only the newest unread slot, so bursts collapse into one jump (`render.py:312`). This explains "about 8 records at once" from code alone.

Render-thread costs that could add freeze (hypotheses):

- `screens.collecting` re-composes every done record every frame (`screens.py:606-610`).
- `art()` computes a new texture the first time each band is seen (`records.py:18-35`).
- Both scale with n and are bounded by a 7-record window plus an art cache.

File sizes: I could not measure. The Glob for `**/ids_*.json` under the repo and the Mac home found nothing, and there is no `~/.timemachine` directory. `DB_PATH` is `timemachine/metadata` (`config.py:14`) and no `*_ids` folders exist there. So there are no real id files on this Mac. The ruling 9a measurement must use a generated 18,000-record fixture. Nothing about frame times has been measured. Everything in this item that is not a code citation is a hypothesis.

## 5. Tests and references

References:

- `test/ui_samples.py:142-146` holds `SCREENS`, with `"S03-collecting": lambda: screens.collecting(ALL, 6, 0.8, 23412)`.
- References are PNGs under `test/reference/ui/screens/<name>.png` and `.../anim/<name>-strip.png` (`ui_samples.REFERENCES`, `:24`; `test_ui_screens.py:530-534`).
- The comparison is `ui_samples.compare` (`ui_samples.py:54-61`) and is tolerant, not byte-equal. A reference passes when the mean channel difference is under 2 and fewer than 10 pixels differ by more than 24. Ruling 12's "byte-equal" is stricter than what the tests enforce. `tools/render_screens.py:53-57` `differs()` is exact-equal.
- Generation: `python tools/render_screens.py --update-references NAME ...` rewrites the named references that differ at all, or only failing ones with no names (`tools/render_screens.py:27-29`, `:148-150`). It refuses without raqm (`:125-128`).
- Golden list: `test/test_ui_screens.py:504-516` `SCREEN_NAMES`. Both new names `S03b-collecting-many` and `S03c-collecting-many-start` must be added to it and to `ui_samples.SCREENS` (checked by `test_references_complete__the_samples_are_exactly_these`, `:555`), plus the two PNGs. The directory listing check is at `:549`.
- Count assertions: `:543-547` `test_references_complete__the_names_are_the_61_and_6` asserts `len(SCREEN_NAMES) == 68` twice. The count becomes 70. The function name says "61 and 6", already stale.
- `:562` checks every screen is 160x128.
- The S18 change (ruling 12) will also hit the `SCREENS` entry for `S18-fetch-failed`, not read here.

Existing tests on Collecting, boot fades and progress:

| Test | File:line | Asserts |
|---|---|---|
| `test_flow__collecting_follows_the_loader_progress_and_the_controls_are_not_wired` | `test_ui_app.py:376` | `last == Collecting((GD, Phish), 1, 40)`, state "collecting", only one extra post per progress call, no commands. |
| `test_date_parity__progress_is_called_after_each_collection` | `test_ui_app.py:3537` | Exact call list `[(1,3,2),(2,3,2),(3,3,4)]`. Breaks if extra progress calls are added to the same callback. |
| `test_date_parity__classic_passes_no_progress` | `test_ui_app.py:3544` | `load_tapes()` works with no callback. |
| `test_r2_the_collecting_screen_holds_too` | `test_fix_pack.py:836` | State stays "collecting" until facts arrive. |
| `test_r2_the_collecting_screen_with_no_saved_date_opens_the_dial_at_once` | `test_fix_pack.py:2040` | The Dial opens at once with no saved date. |
| `test_collecting_box` | `test_ui_render.py:2097` | `assert min(19, 150//n) < 18`, so it needs more than 15 bands. The first frame is a whole push `[(0,0,160,128)]`. Later frames push only `box_of(n, done)`. This is the "old Collecting row" test (ruling 11). `collect()` is at `:2080`, `box_of()` at `:2093`. |
| `test_collecting_box__done_below_0`, `__done_is_n`, `__no_bands` | `test_ui_render.py:2106`, `:2111`, `:2118` | Clamping and box position, and n = 0 giving one picture. |
| `BOXES["collecting"]` | `test_ui_render.py:315` | `panel_rect` of `(3, 103, 22, 22)`. |
| `FIRST_REQUESTS["Collecting"]` | `test_ui_render.py:1593` | A first picture that fails is not followed by boxes. |
| `test_crossfade`, `__the_request_runs_from_the_end_of_the_blends`, `__a_post_in_the_middle_blends_from_what_is_on_the_panel`, `test_crossfade_skipped[...]`, `test_posted_clock_starts_after_start__a_crossfade_keeps_all_its_blends` | `test_ui_render.py:2652`, `:2681`, `:2702`, `:2732`, `:1909` | The blend sequences and exceptions. Ruling 9a2 changes Collecting's way in, not these. |
| Screen tests | `test_ui_screens.py:783`, `:1143`, `:1303-1304`, `:1357`, `:1657-1690` | `:1357` pins count position `(4, 66)` and the font size; `:1657` pins "0/0", an empty record row, `"3/8"`, `"8/8"` and `"1/8"` text; `:1143` pins the id-with-break handling; `:1303` pins extreme widths. All draw `screens.collecting` and assume the 8-band `ALL`. |
| This-day state list | `test_this_day.py:756` | "collecting" is in a state list; I did not read it. |

Fakes to reuse:

- `FlowRig` (`test_ui_app.py`), with `rig.ctl.on_collecting` and `rig.renderer.posts`.
- `rig(make_panel, fake_clock)`, `tick`, `play`, `run_until_idle`, `panel_matches`, `blends` and `Scene`/`NoFade` from `test_ui_render.py` (`:2648`, `:2766`).
- The renderer is driven by calling `step()` with the fake clock.
- `progress_archive` (`test_ui_app.py:3525`) builds a stub `GDArchive`.
- `fp_hold_rig` and `fp_load` in `test_fix_pack.py`.
- No existing test uses a real thread with a GIL-holding loader, so ruling 9a needs a new rig.
- Import rule: `ui/` files other than `app.py` and `adapters.py` may import only the standard library, numpy and PIL (`test_ui_app.py:3549-3555`). The loader changes in `Archivary.py` are outside that limit, and the app passes data in.

## Traps and open edge cases

Behaviour-level (the coordinator or owner should settle these):

1. The "stays byte-equal" claim for `S03-collecting` conflicts with "up to 7 bands at 19 px". `S03-collecting` has 8 bands at 18 px. A window that starts above 7 bands changes that reference. Choose one: the window starts above 8 bands and the old rule `min(19, 150//n)` holds up to 8; or `S03-collecting` is re-generated and ruling 12 amended. The brief's Collecting text also says the reference is "8-band style".
2. Ruling 9d's `+N` has no room on the left of a 7-window: records start at x 6. The design must shift the window or place labels elsewhere.
3. ALL BANDS mismatch: n = 26 for the screen but 25 for `progress`'s total, and Phish loads first with no progress. Every "done" index after Phish's slot is off by one. Ruling 9b/c must say which index space the screen uses: the chosen list, or the loader's.
4. Ruling 9b asks for "each year's chunk". There are no per-year chunks on this path (see the first claims table), only `_get_piece` pages. The brief should say "per page".
5. No progress is reported before band 1 completes, so band 1 can never be shown as loading, and S03c can only be a designed picture, not a real state.
6. After the last progress call, the loader still builds all `GDTape`s and ranks every date (`:2118`, `:1943`). The screen shows N/N for that stretch, up to 3 s more for DIAL_WAIT. Ruling 9c ("never runs ahead of the real loader") and the post-loop work are unrelated, but the "freeze" the owner sees at the end may be that stretch.
7. The record angle resets to 0 on every Collecting post (no `continues`). More frequent progress posts make the jerk worse. A fix needs `continues` or a time-based angle held in `shared[ANGLE]`.
8. `progress`'s `(done, total, count)` signature is pinned by `test_ui_app.py:3537` and fake loaders at `test_ui_app.py:1311` and `test_best_tape_app.py:243`. Adding per-chunk or start-of-band calls means either a new keyword or a second callback; otherwise those tests need updating (ruling 11 list).
9. Ruling 9a2 ("no crossfade into Collecting") can be met with `crossfades = False` on `Collecting`. But `_fades` reads the new request's attribute and also the previous type, so Collecting to Boot still fades (a Boot after Collecting is not currently posted by any path I saw). Boot to Collecting is then a hard cut: the first picture is pushed as ROWS (a diff against the panel). A stalled blend can also still be on the panel from an earlier request, since `_begin` drops the fade state but the panel keeps the blend. The ROWS diff fixes that, because it compares against `display.shown`. I did not check whether `display.shown` could be stale after a failed blend push.
10. `Collecting` needs a `moves_tier` decision. At 26 bands the old per-frame cost could push the tier to 10 fps, which is slower than a 0.15 s step grid can follow.

Detail-level:

- `test_collecting_box`'s `< 18` guard and `box_of` need updating (ruling 11).
- The `S03-collecting` text positions and font sizes are pinned by `test_ui_screens.py:1357` and `:1657-1690`. Keep `(4, 66)` and the counter format `"{done+1}/{n}"`.
- `docs/UI.md:573` (Collecting signature), `:651` (22x22 box) and `:787` need an update, as does `plans/ui-engine/design/SPEC.md:283`, `:610`, `:692` (the SPEC still lists "Running show count" as a fall-back).
- The `crossfade` test names in `test_ui_render.py` mention "A11". No golden list there needs the new names.

## Not checked

- Actual frame times and the freeze cause (no shell).
- File sizes (no id folders on this Mac).
- `PhishinArchive` (`Archivary.py:1198-1260`), `LocalArchive` and the Plex loaders.
- How `config.optd["COLLECTIONS"]` is ordered for ALL BANDS.
- `S18-fetch-failed`'s sample.
- `display.shown` staleness after a failed push.
- The full text of `docs/ARCHITECTURE.md`.
- `test_this_day.py:756`.
- Whether CPython's `json.dump(indent=...)` really releases the GIL as I believe.
