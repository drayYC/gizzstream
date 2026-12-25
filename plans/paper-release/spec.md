---
brief: plans/paper-release/BRIEF.md
briefSha256: aeb56bc0f496573f2e182077d3d4ff7916d125ad486d89b9b5f97516d3ff6775
validationSha256: 9ce5aada35b20c6944b40cc532be8d42a5950e10cceaba6749f4c1073bbceae1
---

# Spec: paper-release

size: standard
build-type: feature
release: timemachine/ui/
release: timemachine/wifi/web/
release: tools/
release: docs/
release: README.md
release: agents/
release: test/
Ungated: none
test-file: test/test_paper_release.py
Close limit: expected to exceed; Close cites the validator's run (R5).
after-merge: H1
after-merge: H2
after-merge: H3
after-merge: H4

## 1. TLDR

- A box shows the paper look unless `ui.json` says exactly `"look": "now"`. `tools/ui_look.py now` writes that line, `paper` takes it out.
- Before the renderer is made, `main` tries the paper look once: import, fonts, one Dial down to panel bytes. If that raises, this run is today's look.
- A load is given up after 60 s, not 20 s, in both looks. A paper flight says "Still loading" from its 15th second. The Dial does not go back by itself while a chosen show loads.
- A switch to the jack waits until mpv has the wanted track open and knows its length, then seeks, then plays.
- The phone page gets fixed colors of the paper look. `docs/UI.md` describes paper as the look, today's under "The earlier look". The README gets three pictures.
- Validation (`plans/paper-release/validation/`): `plan.json`, V1 (all of `test/`, planted pass), V2 (scope, planted pass), after-merge H1 to H4.
- Memo: none; the brief asks for no questions. Choices it leaves open are in section 8.

## 2. Terms

- **now / paper**: the two looks, `Settings.look`. "Today's look" is `now`.
- **Trial**: the one drawing of a Dial in `main`, 4.3.
- **Chosen load**: `Controller.loading` with `quiet` false (a picked show, a random one, a tape of the list, a favorite). **Quiet load**: the next show of tour mode.
- **Place**: track and position in it, as `_do_switch` gets them.
- **Restore**: `App._restore` with an adapter that is not a Sonos room.
- **Step**: 0.25 s, one `self._sleep` of the restore.

## 3. Delta

### Added

- `test/test_paper_release.py`: the tests of section 5.
- `timemachine/ui/paper.py`: `trial()`; `STILL_AFTER = 15.0`, `STILL_LOADING = "Still loading"`.
- `timemachine/ui/app.py`: `_paper_starts(settings)`; constants `PLACE_WAIT = 30.0`, `PLACE_STEP = 0.25`.
- `timemachine/ui/adapters.py`: `PlayerAdapter.set_track(index)`, `PlayerAdapter.open_length(index)`.

### Modified

- `timemachine/ui/settings.py`: `load` (4.1), module docstring and the comment beside `look`.
- `timemachine/ui/app.py`: `main` (4.3), `_restore` (4.5) and their docstrings.
- `timemachine/ui/states.py`: `NO_AUDIO = 60.0`; the return in `_step_dial` (4.4).
- `timemachine/ui/paper.py`: `FlightPart.picture` (4.4).
- `timemachine/wifi/web/layout.py`: the six values, one new rule, the docstring (4.6).
- `tools/ui_look.py`: `main`, docstring, help (4.2).
- `docs/UI.md`, `docs/ARCHITECTURE.md`, `docs/CONTEXT.md`, `docs/CODEMAP.md`, `README.md`, `agents/IMPLEMENTATION.md` (4.7).
- Older tests: only those of 4.8.

### Removed

- Nothing. Today's look stays whole behind `"look": "now"`.

### The brief's facts, corrected from the code

| The brief says | The code |
| --- | --- |
| `load` returns early when the file is missing or cannot be read | There is a third early return: a file that is JSON but not an object |
| `push.prepare` is the first thing that loads the drawing code | It loads `papermoon.looks` only. `paper`, `paper_art` and all six fonts load in `App.__init__`, after the renderer is made |
| A paper look that cannot start ends the program | True for import and fonts. An error in drawing or packing is caught on `ui-renderer`: the box stays up without a Dial and gets no healthy mark. The trial covers all four |
| An error or lost Wi-Fi is shown at once | In the flight itself. With the Dial or a menu over it, it is shown as those screens do today. Unchanged |
| A late show still plays | The sound plays; the message stays until a control is used, and a knob turned on the message first drops the load. Unchanged |
| "in place of the band's name or of Random show" | A third text exists, "Random favorite". It is replaced too |
| Tests that hold `now` takes the key out may change | The same tests hold that `paper` writes the key; that claim falls with ruling 2 as well |
| Package text, OV-54: the phone page takes the colors of the show | No show plays then; ruling 4 replaces it |

## 4. Contracts

### 4.1 `settings.load`

- It starts from `Settings(look="paper")`, so each of the three early returns gives paper. Their three log texts stay as they are, and no second line is added.
- `look` in the file: `"now"` gives now. `"paper"` or no key gives paper without a line. Any other value (`"Now"`, `"now "`, a number, `null`, `true`, a list)
  gives paper and one warning: `ui.json: look is not "paper" or "now"; using the paper look`. The comparison is `==` on the text, no trimming or case folding.
- The value itself is never logged. Class default `Settings.look = "now"` stays; its comment says that `load` gives paper unless the file says now.
- `save` is not changed: it starts from the file and never writes `look` or `paper_fps` from the settings.
- `fps_cap` stays today's look's and `paper_fps` the paper look's: a file with `"fps_cap": 20` and no `look` runs paper at 30.
- `settings.py` still imports no drawing code and does not hold the text `papermoon`.

### 4.2 `tools/ui_look.py`

What the box showed before: `old = "now" if data.get("look") == "now" else "paper"` (an unknown value and a missing file are paper, as 4.1).

| Call | `look` | `paper_fps` | File |
| --- | --- | --- | --- |
| `now` | set to `"now"` | taken out | always written, also when there was none |
| `paper` | taken out | left | written if there was a file; none is made |
| `paper --fps N` | taken out | N | always written |

- Other keys keep their value and order; `look` keeps its place if present, else it goes last. Mode, symlink, temporary file, restart, exit codes and texts of errors stay.
- Printed: `look: {old} -> {now or paper}`, before the restart, as today. `now -> now` and `paper -> paper` are possible.
- A broken file: exit 2, "nothing was changed", as today. `now --fps` stays an error. Standard library only.
- Docstring: paper is what a box shows by itself; `now` writes the line that brings the earlier look back; `paper` takes it out.

### 4.3 The trial

`_paper_starts(settings) -> bool` in `app.py`, called by `main` when `settings.look == "paper"`: after the board, before `Display(...)`, so before the renderer and `App`.
It uses no object of the panel.

1. It keeps `sys.getswitchinterval()`.
2. In one `try`, with imports inside the function: `from timemachine.ui import paper, paper_art, push`; `push.prepare(settings)`; `paper.trial()`. True.
3. `except Exception as e`: `logger.error("paper: cannot start, today's look instead: %s", type(e).__name__)`, the switch interval is put back,
   `settings.look = "now"`. False. Nothing else is logged: no text of the error, no traceback.

`main` then reads `settings.look`: paper gives `push.PaperRenderer` at `paper_fps`, now gives `Renderer` at `fps_cap`. `push.prepare` runs exactly once in a start, inside the trial.
`App.__init__` and the loader read the same `settings.look` and are not changed. With `now` in the file `_paper_starts` is not called and nothing of the paper look is loaded.

`paper.trial()` draws one Dial of a fixed show written in the function (a Grateful Dead show, May 8 1977, a few show days and year counts) the way the first Dial of the app is drawn:
`_dial_view`, `_new_dialer`, `frame(0.0)`, `core.to565`, then the big-endian bytes the panel takes (40,960). It returns those bytes. It queues no `Job`, starts no thread,
reads no file but code and fonts, and is not one of the makers of `Job`.

- **What is kept:** the loaded modules, the six opened fonts, and what the drawing code keeps at module level (masks, letters). No `Dialer` is handed over: the app's first Dial is
  of another show. Measured on the Mac: the app's first Dial takes 7.6 ms after the trial, 11.8 ms without it.
- **What is undone on failure:** the switch interval and `settings.look`. Modules already loaded stay in memory, unused. `looks.OWN` stays set and is read by nobody in today's look.
- **The file** is not written, so the next start tries again. `ui_settings.save` in that run leaves the `look` line as it is on disk.
- **Failures it covers:** a module that cannot be imported, a missing or broken font (all six are opened on import), an error in drawing, an error in packing.
- An error that comes only later, with another picture, is handled as since builds 2 and 3.

### 4.4 A slow show

**60 s.** `states.NO_AUDIO = 60.0`; both uses in `step` stay as they are: a quiet load, and a chosen one in "travel" or "dial". It counts on the controller's clock from
`loading.started`; choosing the same show again starts it over, as today. An error of the player and a lost Wi-Fi do not wait for it.

**The Dial.** In `_step_dial` the return to Playing after `IDLE_RESET` (30 s) needs one more condition: no chosen load is under way (`self.loading is None or self.loading.quiet`).
In both looks. Without this rule a knob turned in a slow flight would bring up the earlier show after 30 s, the chosen load would go on unseen and nothing would give it up; at 20 s
that could not happen. With no earlier show playing or paused there is no return, as today.

At 60 s on the Dial `_cancel_load` runs; it is not changed. What it does depends on the play it gives up:

- **The play is still pending** (its call has not returned, or it returned without sound): the player is stopped, `play_state` becomes "stop", the box is silent and the Dial stays, as today at 20 s.
  There is no return: the player no longer holds the earlier show.
- **The play has already failed and returned** (the Dial shows no error for it, as today): only the load is dropped and no stop is sent. The earlier show's state stands, and the next step returns to it if it
  is playing or paused and 30 s have passed without a control.

**Every other way a chosen load outlives 30 s.** No further rule; nothing below is changed code.

| Where | What happens |
| --- | --- |
| Menu, tape list, band picker, a timed notice over the Dial | As today nothing gives the load up while they are up. They close by themselves to where they came from; on the Dial the load is then shown until 60 s, or dropped at once if 60 s are over |
| SELECT on the show already playing (Dial, tape list, band picker, a menu list) | Playing at once, as today. The load goes on behind it without a limit until its sound comes; an error of it is not shown there. A knob that opens the Dial after 60 s drops it. From the Dial this can begin in the first 20 s of a load today, in the first 60 now; from a list whenever the list is up |
| "No Wi-Fi" notice | Tries again every 10 s until a control closes it, as today |
| "Didn't load" screen | The load stays until a control is used, so late sound still plays, as today |
| Sleep | The load goes on under the dark screen, as today; waking to the Dial drops it if 60 s are over |

**"Still loading".** In `FlightPart.picture(now)`, before the frame is asked for: when `self.landed is None` and `now - self.start >= STILL_AFTER`, `self.trip.label = STILL_LOADING`.

- It replaces the band's name, "Random show" and "Random favorite". The drawing code puts it in capitals and sets it in its own place, heart included; nothing else of the flight changes.
- Its clock is the flight's own, from its start. A second post of the same show does not begin a new flight, so it does not reset. A notice, a volume bar or a menu over the flight
  does not stop it. A new flight (another show, or the same after the flight was left) starts at 0.
- It stays until the landing begins; then the words of the landing come as today. Sound that comes at 14 s: it is never said.
- Today's look says nothing new.

### 4.5 The place on the jack

**Why not `duration` alone.** mpv's documentation: `duration` is unavailable when unknown, and it is the length of the file that is open. After `playlist-pos` is written, the old file stays
open for a moment, and so does its `duration`; `playlist-pos` already names the new one ("not necessarily the currently playing file"). `playlist-playing-pos` is the entry that is
loaded, playing or being unloaded, else -1. So a length belongs to track n if `playlist-playing-pos` is n and `duration`, **read after it**, is a number.

In `adapters.py`, jack only:

- `set_track(index)`: writes `playlist-pos` when it is not `index`, through `_set_property`. Returns True when it wrote. mpv keeps `pause`. A write of the current value does nothing in mpv.
- `open_length(index)`: reads `playlist-playing-pos` first; if it is not `index`, None. Then reads `duration`; a number (not a bool) or None. Both through `_prop`, so an error is None.

`App._restore`, branch of the jack. `GDPlayer.seek_to` is no longer called there.

1. `adapter.set_track(track)`. If it wrote, one step: until mpv has acted, the file being closed can be the wanted one (the way back after a failed switch).
2. `pos` is None or 0 or less: no wait and no seek, go to 5. The track begins at its start by itself.
3. Wait: read `open_length(track)`; when it is a number, go on without a step. Else a step and again, until `PLACE_WAIT` has passed on `self.clock()` or
   `int(PLACE_WAIT / PLACE_STEP) + 1` reads are done, whichever is first (a clock that stands still ends too). The model is `_wait_ip`.
4. `pos` greater than the length is a failure. Else `adapter.player.seek(pos, reference="absolute")`. mpv refuses a seek in the short moment between "file open" and "playback set up":
   if the call raises, one step and one more try; a second error is the failure.
5. "play": `adapter.play()`, also after a failure, so the track plays from its start. Any other state (paused, stopped, ended): nothing; the player was paused by the load and stays silent, at its place
   or, after a failure, at 0:00.

The play state counts only in step 5, as today: a stopped or ended show gets its track and place too. After a stop the place is normally track 1 at 0:00, so step 2 ends it without a wait; an ended show has
the last track and the last place read there, and Play goes on from it, as today.

- **Log:** a failure of 1, 3 or 4 gives exactly one warning in this function: `position not restored: %s (code %s)` with the kind of error and `_code(e)`; for the wait that ran out the
  kind is `TimeoutError`, for a place past the end `ValueError`. Success gives none. No title, address or path is logged. If step 1 raises, go to 5. `adapter.play()` keeps its own line and may raise as today.
- **Stop of the app:** when `self._stop` is set, the wait ends at the next read, without seek, play or log line. `stop()` is not held up beyond its own limit.
- **Both call sites** (the new player, and the old one after a failed switch) go through it unchanged. `_do_switch`, the branch of the room, `map_track` and `GD.py` stay.
- The screen stays on the switching screen until `switched` is posted: up to about 40 s in the worst case (30 s here, 10 s in `play`).

### 4.6 The phone page

`layout.py`, names kept, values repeated by hand (the package imports no UI). `canyon` is in `looks.POOL`, not in `looks.GELS`. `letters.INK` is a float32 array: it is compared as
`tuple(int(v) for v in letters.INK)`; the others are tuples of ints. Contrast by WCAG 2, computed:

| Name | Value | In `papermoon` | Used for text on | Contrast |
| --- | --- | --- | --- | --- |
| `BLACK` | (12, 8, 30) | `looks.POOL["canyon"][6]` | page ground; text of the button on `AMBER` | 11.83 |
| `INK` | (255, 243, 222) | `letters.INK` | ground; rows and fields (`OFF`) | 17.89; 14.77 |
| `AMBER` | (255, 190, 40) | `letters.AMBER` | the notice on ground; ground of the button | 11.83 |
| `MUTE` | (255, 198, 130) | `looks.POOL["canyon"][1]` | headings and notes on ground; lock and placeholder on `OFF` | 12.77; 10.54 |
| `OFF` | (40, 20, 76) | `looks.POOL["canyon"][5]` | ground of rows and fields | none |
| `FAINT` | (172, 60, 72) | `looks.POOL["canyon"][3]` | border of a field, no text | none |

- One new rule in `STYLE`: `input::placeholder{color:<MUTE>;opacity:1}`. Without it the browser picks a grey of its own for "Network name".
- No other rule, no size, no word, field, address or header changes. Nothing is fetched from outside. `setup.py`, `router.py`, `server.py` are not touched.
- Docstring: the colors are fixed ones of the paper look, repeated here because the package must not import the UI; a test holds them equal.

### 4.7 Docs

**`docs/UI.md`.** Headings that tests cut by keep name and level: `## The paper look`, `### Settings`, `### The full-screen art`, `## Input model`, `## Adding a scene`, `### Overrides`,
`## The menus`, `## Favorites`, `## Art packs`, `## The phone page: adding a page`. Exactly one ```` ```python ```` block stays. No line of today's look is deleted.

- The introduction says: Paper Moon is what a box shows; today's is "The earlier look", behind `"look": "now"`; where each is described.
- A new section `## The earlier look` directly before the first section that describes only today's drawing. It is a short frame: how to switch it on, and a list of links to the sections
  that belong to it. Those sections stay where they are at their level; sections that belong to both looks (input, menus, favorites, settings) say so in their first line where it is not clear.
- `### Settings`: `look` default `"paper"`, only exactly `"now"` is the other; the sentence on a wrong value; `fps_cap` is the earlier look's. The row of Travel and the sentence with 20 s say 60 s;
  the flight says "Still loading" from 15 s; the Dial's return.
- "Where it stands": the default since this build, H1 to H4 still to be done by the owner. "Switching it on" keeps its heading and says what the tool does now, both ways, and what the trial does.
- "The phone page": the colors of 4.6, equal to `papermoon`, and the contrast rule for a new page.
- "What was decided": GZ-D-055, GZ-D-065 (with the Dial's return), GZ-D-066, GZ-D-067 (the trial), GZ-D-068 (the phone page's colors). The older bullets stay as written; the one of
  GZ-D-048 gets the words "until GZ-D-055".

**`docs/ARCHITECTURE.md`.** Start: the trial between board and display. Row `ui.json`, Settings, the import rule of `push`/`paper`/`paper_art` (now also `_paper_starts`), 60 s, the restore on the jack in
place of what is said of `seek_to`'s wait there; the list of tests. One new D number, the next free after a new `grep` (D-652 today): a length is read only after `playlist-playing-pos`.
**`docs/CONTEXT.md`.** A box shows Paper Moon unless its owner switched the earlier look on. "The points above" are marked as the earlier look's. "Not yet checked on a real box" stays until H1 to H4.
**`docs/CODEMAP.md`.** The new test file, `tools/ui_look.py`, counts that changed. **`agents/IMPLEMENTATION.md`.** One entry `### <date> paper-release` on top, with the pointer to `REPORT.md`.
**`README.md`.** After the sentence on the new screen: one sentence and three Markdown images, linked in place from `test/reference/papermoon/screens/`: `S04b-dial.png`, `S06a-playing.png`,
`S10a-menu.png`, each with alt text. No other picture. The paragraph on `artists.json` and `tools/artists.py` stays.

`MALLOC_ARENA_MAX` is set nowhere. Docs do not mention it as a setting.

### 4.8 Older tests that change

Only the lines that became false change. Each with old and new claim in the commit message and in REPORT.md.

| Test (line at 3b40aad) | Old claim | New claim |
| --- | --- | --- |
| `test_paper_engine.py` :507-515 | missing or unknown look is now; only "paper" is paper | missing is paper, no line; unknown is paper, one line; only "now" is now |
| :631-649 | `paper` writes the key, `now` takes it out; an unknown value counts as now | `now` writes it, `paper` takes it out; an unknown value counts as paper; the printed lines |
| :652-659 | no file: `paper` makes one, `now` makes none | no file: `now` makes one, `paper` without `--fps` makes none |
| :662-668, :707-711 | content of the file after `paper` | the same without the key |
| `test_ui_app.py` :2604-2630, :2773-2789 | a loaded default equals `Settings()` | equals `Settings(look="paper")` |
| `test_ui_app.py` :475-485, :2520-2527; `test_show_end.py` :831-842, :1160-1168; `test_paper_stage.py` :3110-3126; `test_paper_lists.py` :2013-2024 | given up at 20 s | at 60 s |
| `test_ui_app.py` :689-722, :739-757 | a load whose play came back with an error is over after 25 s | after 65 s |
| `test_this_day.py` :910-926, case `timeout` | behind a menu, 20 s pass and the quiet load is given up | the load is made 60 s old at once and is given up, because a menu closes by itself after 30 s |
| `test_this_day.py` :940 | comment says 20 s | comment says 60 s |
| `test_wifi_web.py` :417-422 | the page's colors equal `ui/theme.py` | equal the `papermoon` values of 4.6; the import of `theme` goes if nothing uses it |
| `test_ui_menus.py` :1457, :1496, :1509; `test_fix_pack.py` :730 | a switch to the jack is `seek_to`, `play` | track, seek, `play` in this order |

Rig only, no claim changes:

- `SpJack` (`test_ui_menus.py` :1155) gets `get_prop`, `_set_property`, `seek`, with `playlist-pos`, `playlist-playing-pos`, `duration`; `GdJack` (`test_show_end.py` :654) gets
  `playlist-playing-pos`; `Jack` (`test_favorites.py` :4531) gets what the restore reads, if a test needs it. A rig keeps its name.
- `sp_world` (`test_ui_menus.py`), which makes the app around `SpJack`, may pass it a `sleep=` that moves the fake clock; the clock then needs a name there.
- `test_ui_menus.py` :1815-1824 loads a file without `look` and wants today's look: its file gets `"look": "now"`.
- `MainRun` and `START_PROBE` (`test_paper_engine.py`) and `sleep=` of a `make_app` call, only if a test needs it. `push.prepare` once per start stays claimed.

No rule goes into the product because a fake lacks something. A test not listed here that fails is a fault of the new code, or it needs today's look without asking for it, or a clock for
the new wait. The last two may be changed in any older test file, in exactly these forms, the ones V2 accepts:

- `look="now"` as a keyword of a call;
- the pair `"look": "now"` in a dict;
- the text `"look": "now"` inside a string (the text of a file);
- `sleep=` in a call of a function whose name ends in `make_app`.

Nothing else: no assignment to `.look`, no monkeypatch, no new helper. Each use outside the lists above is noted in `AMENDMENTS.md`. Comments, layout and imports are free.

## 5. Requirements

Each has tests named `test_r<n>_...` in `test/test_paper_release.py`, except R21 and R22. Fake clock, HOME of its own, no network.

**Which look**

- **R1 Every state of the file (ruling 1).** No file, unreadable, not JSON, not an object, no key, `paper`, `now`, `Now`, a number, `null`: look and number of log lines as in 4.1.
- **R2 The app never writes the key (ruling 1).** After `save` from each state of R1 that is an object, `look` and `paper_fps` are on disk as before; with no file, neither is written.
- **R3 `now` is today's look in full (ruling 1).** From a file with `"look": "now"`: `Renderer` at `fps_cap`, 15 menu rows, today's scenes, no module of `papermoon`, `paper`, `paper_art` or `push`
  loaded, `_paper_starts` not called. That the pictures of `test/reference/ui/` are the same is held by the older tests, unedited (V1), and by V2.
- **R4 An old file (ruling 1).** `"fps_cap": 20` with today's scene names and no `look`: `PaperRenderer` at 30, no log line on the look, the paper menu, the file as before.
- **R5 The tool (ruling 2).** Each row of 4.2 from no file, `{}`, `paper`, `now`, `Now`, with and without `paper_fps`, a linked file and a broken one: content, order of keys, printed line, exit code;
  there and back gives a file that `load` reads as it did at first. After each call `load` gives the look the tool printed.

**The trial**

- **R6 Order and what stays (ruling 3).** Board, trial, display, renderer, app; `push.prepare` once; no thread and no `Job` from the trial; it returns 40,960 bytes, and they are those of the same Dial drawn directly.
  After it, the app's first Dial opens no font again and imports no module.
- **R7 A failing trial (ruling 3).** For an import, a font, a drawing error and a packing error, each: one log line with the exact beginning and only the kind of error; `Renderer` at `fps_cap`; today's Dial
  is on the panel; today's menu order; the healthy mark is recorded; no `freeze_memory`; the switch interval as before; `ui.json` byte for byte the same, and a later `save` in that run writes no `look`; a second
  start without the fault is paper.
- **R8 Its cost (ruling 3).** In a fresh interpreter on the Mac, what the trial adds is at most 0.5 s: import, fonts, Dial and packing together stay under it (best of three).

**A slow show**

- **R9 60 s (ruling 7).** Sound at 14, 16, 25 and 59 s plays and is shown, with no message; at 61 s the message came at 60 s and the sound still plays. For a chosen show, a random one, one of the tape
  list and tour mode's quiet load; in both looks.
- **R10 The Dial during a load (ruling 7, B1).** An earlier show plays, a show is chosen, a knob is turned at 5 s: the Dial is still up at 36 s and at 59 s, in both looks; sound at 50 s brings the chosen show.
  At 60 s with the play still pending: the player is stopped, `play_state` is "stop", the Dial stays, also 40 s later. At 60 s with a play that failed at 10 s: no stop is sent and the earlier show's screen
  is back. A menu and a tape list opened during the load close by themselves to the Dial, and the load ends as above. Without a chosen load the Dial returns after 30 s as before.
- **R11 "Still loading" (ruling 7).** Not at 14.9 s, there at 15 s and until the landing begins, in place of each of the three texts; not reset by a second post, a notice, volume or menu; reset by a new flight;
  not said when the sound came before 15 s. Every other pixel outside the band line equals the flight without it. Today's look: no change.
- **R12 Controls and errors in a long flight (ruling 7).** At 30 s each control does and shows what it does at 5 s; a player error and a lost Wi-Fi at 5 s and at 30 s are shown at once with the same message.

**The place on the jack**

- **R13 The wait (ruling 8).** On a fake mpv whose `duration` is None for 0, 3 and 12 s, for the first, a middle and the last track: track, then seek to the place, then play; no play before the seek; no step when the
  length is known at the first read of the right track. The length of the track or tape before, still readable, is not taken. `GDPlayer.seek_to` is not called.
  The fake binds the real `play`, `seek_to`, `jump_to` and `fseek` of `GDPlayer`, as `GdJack` does, so the unchanged `_restore` loses the place on it; one test calls that `seek_to` with `duration` None
  and holds that the place is lost.
- **R14 No length, no seek (ruling 8).** `duration` None for 40 s, a place past the end, and a seek that raises twice: the track plays from its start, exactly one line. A seek that raises once is tried again and works
  without a line. Never more than 30 s of the clock before play.
- **R15 Play states and both ways (ruling 8).** Paused, stopped and ended: at its track and place, not played, also after a failure; Play then goes on from there. Position 0 or None, in each state: only the track, no wait. The same after a failed switch back to the jack. Both looks;
  `switched` is posted exactly once each time.
- **R16 The wait ends (ruling 8).** With a clock that stands still, after a bounded number of reads; when the app stops, at the next read, without seek, play or line.

**Phone page and docs**

- **R17 Colors (ruling 4).** The six values equal `papermoon`'s as in 4.6, `INK` as a tuple of ints; each pair of text and ground that the served pages use, placeholder included, has 4.5 or more, computed in the test from the CSS.
- **R18 Nothing else of the page (ruling 4).** Fields, words, addresses and headers of each page as before; no address outside, no font, no file, no script.
- **R19 Docs (rulings 1, 2, 5, 6, 7).** `look` is `"paper"` in the settings table; `## The earlier look` exists and links to headings that exist; the five decisions stand in `UI.md`; no doc still says that today's look is the
  default or that a load ends at 20 s, apart from older decisions and logs; `MALLOC_ARENA_MAX` is in no file of the program or the services.
- **R20 README (ruling 6).** Exactly the three pictures, their files exist, `S12-info` is not named.

**Whole**

- **R21 Untouched paths (brief, "No other behaviour changes").** The diff holds only the files section 3 names (older tests changed only as 4.8 allows) and `plans/paper-release/`; nothing of
  section 7. Of `agents/` that is `IMPLEMENTATION.md` alone. Proven by V2.
- **R22 The whole suite (brief).** All of `test/` is green; `test_paper_release.py` takes at most 60 s alone; each long command stays under 9 minutes. Proven by V1.

## 6. Human checks

After the merge, on unit 1, by the owner; none stops the build. Commands go in REPORT.md. The gift box is used for none of them.

- **H1** From the version before the merge, with `ui_look.py now` run there first so that no `look` line is left, Update in today's menu: it comes back in paper by itself and is not undone.
- **H2** A night with 1 GB: no restart of the app, 200 MB or more available, 29 pictures a second or more.
- **H3** The phone page from Settings > Wi-Fi: it matches the box, reads well and works.
- **H4** Speaker to the Office and back, in the first and in the third song: the song carries on within a few seconds of its place.

Then two days on unit 1 before `origin/main` goes to `stable`.

**Threats.** The page keeps its fields, checks and headers; only colors change. The new log lines hold kinds of errors, never a value of the file, a title, an address or a path. No new input, port or permission.

**Risk.** Highest: the gift box changes at its next update with nobody there. Covered by the trial, the healthy mark and rollback of today, and H1 before `stable` moves. Next: `playlist-playing-pos` and the refused seek
are proven on a fake mpv only (the library is not on the Mac); H4 proves them on a box.

## 7. Out of scope (each absent from the diff)

- `timemachine/ui/papermoon/`, `timemachine/GD.py`, `timemachine/updater.py`, `timemachine/sonos.py`, `timemachine/bin/` and the service files, everything under `test/reference/`, `plans/paper-engine/`.
- `timemachine/wifi/web/setup.py`, `router.py`, `server.py` and the rest of `timemachine/wifi/`.
- `MALLOC_ARENA_MAX`, any other memory setting. Removing today's look (build 6). A menu row for the look.
- A new picture file. A change of `tools/ui_demo.py` (its `--look` default stays `now`) or of `tools/art_pack.py`.
- A resend of a slow show, a shorter time-out for archive.org, a change to the switch to a room.

## 8. Defaults taken

The brief asks for no questions. Each of these is the way that changes less; the approval card lists them. B4 was dropped in review; its number is not used again.

- **B1** While a show you chose is loading, the date screen no longer jumps back to the earlier show after 30 s. It stays until the show starts or is given up at 60 s. Then the sound stops and the date screen
  stays, as it does at 20 s today; if the show had already failed to load, the earlier show plays on and its screen comes back. Both looks.
- **B2** If a show moves to "This box" and archive.org is slow, the switching screen can stay up to about 40 s, and controls wait until it is done, as they do on that screen today.
- **B3** A place that cannot be found again: the song starts from its beginning. A paused or stopped show then stays silent at the beginning.
- **B5** "Still loading" also takes the place of "Random favorite", and stays when a menu or a message was over the flight in between.
- **B6** `ui_look.py now` always writes the file, also on a box that had none. `ui_look.py paper` makes no file.
- **B7** On a broken `ui.json` the box shows the paper look; the tool still refuses to change the file.
- **B8** If the paper look cannot start, only the log says so. The screen shows today's look without a message.
- **B9** The phone page's headings and notes are light orange, its fields dark violet with a red border, all from the gel `canyon`. The grey hint text in the network field gets a readable color.
- **B10** The demo tool on the Mac still starts in today's look unless told otherwise.
- **B11** `docs/UI.md` keeps its order; the earlier look gets a section that links to its parts, so that nothing is lost for build 6.
