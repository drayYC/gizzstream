---
brief: plans/paper-lists/BRIEF.md
briefSha256: 97df6ec9bc39f48dc670979ef8935da47fd832881882a44788b171f42ad4297c
validationSha256: a40f73e4865211625049537f04afb3dc4f0ffceb3412148989fbd9339414ac93
---

# Spec: paper-lists

size: standard
build-type: feature
release: timemachine/ui/
release: docs/
release: tools/
release: agents/
release: test/
Ungated: none
test-file: test/test_paper_lists.py
Close limit: expected to exceed; Close cites the validator's run (R5).
after-merge: H1
after-merge: H2
after-merge: H3
after-merge: H4

## 1. TLDR

- In the paper look every list, question and message is drawn by `ui/papermoon/`. Only "Screen trouble" stays plain.
- The requests of the Controller get one new field, `data`: what the picture says, not how it looks. It is filled only when the
  Controller was told the paper look. Today's look posts, draws and pushes what it does now.
- The Scene keeps the Dial, Playing, the flight or the rose *under* a list or a message, so it is back at once.
- The paper look has a menu of ten rows and a Settings level (GZ-D-053). Their order is data in `menus.py`.
- The new parts live in a new module, `ui/paper_lists.py`: `paper.py` has 1,158 lines and would pass 1,500.
- Validation (second dispatch, `plans/paper-lists/validation/`): `plan.json`, V1 (all of `test/`, planted pass), V2 (scope), after-merge H1 to H4.

## 2. Terms

- **Screen kinds**: dial, flight, landing, playing, art, closing, and a saving notice over one of them. As in build 2.
- **Cover**: a part of this build: list, message, volume, info, code, collecting, or today's plain picture in their place.
- **Under**: the part of a screen kind that is kept while a cover is on.
- **Level**: a list of the Controller: menu, settings, thisday, favorites, artist, speaker, confirm; and Tapes and Bands, which are states of their own.
- **Foreign**: a request that the Scene does not draw. It goes to the renderer as it is, and the Scene is dropped (`Front._queued`).
- **Night**: the package's object for one show's look. **Home** is the Night of `adapter.face("", "TimeMachine")`.
- **Reference**: `test/reference/papermoon/screens/<name>.png`, compared from the panel with `ui_samples.compare`.
- **Section 9**: of `plans/paper-engine/design/SPEC-OVERHAUL.md`; copied in `discovery-notes-design.md` section 1.

## 3. Delta

**Added**

- `timemachine/ui/paper_lists.py`: the cover parts, the table of messages, the texts of rows with a venue, the fitting of names. It does
  not import `paper.py`; `paper.py` imports it.
- `test/test_paper_lists.py`.

**Modified**

- `timemachine/ui/anim.py`: `Row`, `ListData`, `Said` (4.1); the field `data` on `Static`, `ListMenu`, `Boot`; `RandomTrip.favorite`.
- `timemachine/ui/menus.py`: the paper menu's order, names, second lines and parents; "settings" in `LEVELS`; the functions that make `ListData`.
- `timemachine/ui/states.py`: the keyword `paper`; the Settings level; `data` on every `Static`, `ListMenu` and `Boot` it posts.
- `timemachine/ui/paper.py`: `KINDS`, `Screen`, `_Run`, `Scene` (`under`, covers), `Front._kind`.
- `timemachine/ui/app.py`: `paper=` to the Controller; `on_shown` unwraps a `Screen`.
- `test/test_paper_stage.py`: at most the five tests of 4.12. `docs/`, `agents/`: 4.12.

**Removed**: nothing.

**The brief's facts, corrected from the code**

| Brief | Code |
| --- | --- |
| `states.py:907` is one of the lists | It is Can't play, also a `Static`; it gets data too |
| `Boot` with a title: starting, updating, restarting, Wi-Fi setup | Also the change of band (`_artist_switch`) |
| Restart waits for `on_shown` | It waits at least 1.0 s and at most 5.0 s. The moon sets in 2.0 s, so a quick reboot can cut it (B8) |
| V1 and V2 find their starting point from git | Only V2 does. V1's base count is a number: 8,668 expected, to be measured |
| The label of a random favorite is pinned by an older test | None pins it |
| 2 px above 33 squares, a margin of 4 | At exactly 33 squares the package cuts the top margin to 8 px. The box's own name (`TimeMachine-` and four signs) gives 29: size 111, margin 12 px on all sides |
| Section 9 has every text | It lacks the update result "Rolled back" and some second lines (4.5) |
| "Never cut in the middle of a word" | `letters.fit_to` cuts by the letter. So the caller shortens at a word first (4.10) |

## 4. Contracts

### 4.1 Data on the requests (ruling 1)

In `anim.py`, frozen, plain values and tuples only, no import from `papermoon`:

    Row(key, name, value="", flags="", look=None, part=None, venue=None)
    ListData(level, rows, sel, title="", small="")
    Said(kind, names=(), look=None)

- `key`: a tuple that says which row it is while the list is rebuilt: `("back",)`, `("room", name, n)`, `("fav", band, iso)`, `("tape", id)`.
  `n` counts rooms of the same name.
- `value`: a text, or `(stars, text)`. `flags`: "", "on" (in use) or "dim" (cannot be chosen).
- `look`: `(collection, screen name, (month, day, year) or None, (first, last) or None)`; None wears the look of the list itself.
- `part`: how much of a favorite's copy is here, 0.0 to 1.0; None: whole, or not a favorite.
- `venue`: the raw venue line of a dated row, or None when the row has none or it has not been read. The Scene writes the hall and town (4.5).
- `level`: the level's name, or "tapes", "bands". `title` and `small` are the question and its note.
- `Said.kind`: a word from the table in 4.6, or "volume", "info", "code". `names`: what the kind needs, in the order of the table.
- New field, last, on `Static`, `ListMenu` and `Boot`: `data: object = field(default=None, compare=False, repr=False)`. `about` stays as it is and
  separate: it says that a notice may be drawn *on* a screen; `data` says what to write when it is not.
- `Collecting` carries all it needs already. `ShutDown` has one meaning, so its class is its kind.
- Kinds are given where the request is made, never found by comparing today's words. Room, SSID and date are passed by themselves:
  `show_notice(..., data=None)`, `_show_notice`, `_wifi_failed`, `_wifi_refused`, `on_switched`, `on_power`, `_cant_play`, `_post_setup`, `on_update`.
- A `Static`, `ListMenu` or `Boot` without data stays foreign, as in build 2.

### 4.2 The look, the menu and its way back (ruling 2)

- `Controller.__init__(..., paper=False)`: a keyword, stored as `self._paper` before the first post. `app.py` gives `paper=self._paper`.
  The Controller never reads `settings.look`.
- The helper `Controller._data(make)` returns `make()` in the paper look and None in today's. With None every request is equal to today's in every field.
- `menus.py` gets, beside `MAIN` (unchanged, 15 rows) and `main_rows` (same signature):
  - `PAPER_MENU`: level -> ((name, action), ...) in the order of the brief. "menu": Random show, This day, Favorites, Artist, Tapes, Speaker, Volume,
    Tour mode, Settings, Back. "settings": Visuals, Wi-Fi, Info, Update, Restart, Shut down, Back.
  - `parent(action, paper)`: the level that holds an action: always "menu" in today's look, else found in `PAPER_MENU`.
  - `level_actions(level, paper)`: the (name, action) pairs of a level. `_menu_choose` runs the action **at the chosen place**, not by the row's text.
  - `paper_rows(level, ...)`: the rows of both levels as `Row`, with the same rules for missing (Favorites) and muted rows as `main_rows`.
- `_level_rows("menu" or "settings")` in the paper look gives `RowView`s of the same ten or seven rows, for the knob and for today's drawing in 4.9.
- "settings" is added in: `LEVELS`, `TOUR_QUIET`, `PRESS`, `TURN`, the idle tuple of `_step_screens`, `_level_rows`, `_post_level`, `_menu_choose`, and
  there is a `_row_settings`. In today's look nothing leads there.
- The literals "menu" in `_row_visuals`, `_row_tour`, `_update_control`, `_info_close`, `_confirm_open` (restart, shut down, Wi-Fi) and `on_power` become `parent(action)`.

| From | Control | Leads to |
| --- | --- | --- |
| Settings | Back row, Month | The menu, on its Settings row |
| Settings | Stop, or 30 s without a control | The screen the menu was opened from |
| Visuals | Select | Stays in Settings, on Visuals |
| Info | any control, or 60 s | Settings, on Info |
| Update, after its last text | any control | Settings, on Update |
| Question on Wi-Fi, Restart, Shut down | Cancel, Month | Settings, on its row |
| The same questions | Stop, 30 s | As today's questions: the screen the menu was opened from |
| Restart or Shut down refused | its 4 s, or any control | Settings, on its row |
| Wi-Fi setup ended or refused | | The Dial, as today |

All else (Day, Year, Play, the music controls, holds) does in Settings what it does in the menu.

### 4.3 The Front and the kinds (on `ui-app`)

- `KINDS` gains `ListMenu: "list"`, `Boot: "message"`, `Collecting: "collecting"`, `ShutDown: "message"`. A `Static` is told by its data:
  `ListData` is "list"; `Said` is "volume", "info", "code" or "message". `ListMenu` and `Boot` without data: None (foreign).
- `Front` remembers what the request before was: a screen, a cover, or foreign. It replaces `_paper`.
- A `Static` with `about` is "saving" only when the request before was a screen (a saving notice counts as one). Otherwise its `data` makes it a
  message. So a save from the Favorites list, a menu or a notice is a message of its own (4.6), and from Playing or the Dial it is build 2's.
- `Front.hold` cuts the postmark ahead only over a screen, as now.

### 4.4 Covers and what is under them (on `ui-renderer`)

`Scene.under` is the kept part, or None. In `_apply`:

- **A cover comes.** If the part on is of a screen kind, it moves to `under`: not cancelled, not told to leave. The cover becomes `part`.
  If a cover is on already, the new one takes its place and `under` stays. The same level, or a message with the same title and moon, updates the
  part that is on instead.
- **A screen kind comes while a cover is on.** The cover goes, `part = under`, `under = None`, and the ordinary `_to_...` method of build 2 handles the
  message as if there had been no cover. Exceptions: the table below, and a Dial message whose under is not a Dial. That starts a new Dial at its own date, not
  the one that turns away from the show that plays: no knob opened it.
- **Covers leave alone:** `last`, `dial`, `show`, `state`, `kept_night`, `night`, `t0`, `up`, the jobs. They do set `picture`.
- **`under` is let go** (cancelled) when the show can not come back: messages "starting", "looking", "loading", "switching", "didnt-load" and Collecting; and
  on every `drop()` (sleep, a foreign request, an error in a screen or a message). "didnt-load" is there because its flight has failed: SELECT asks for the
  same show again, and a kept flight would take that for the journey it is already on and start none.

| Under | While covered | When its screen is posted again |
| --- | --- | --- |
| Dial | Stands | `_drawn = None`, so the time away is no step; first picture complete; the date of the message, at once or by a turn as build 2 has it |
| Playing | Its clocks run on, nothing is drawn, a stage job may finish | Same show: goes on, the record at its angle of now, state and song from the message. Another show: the new one at once, as on a fresh screen; the kept part is let go |
| Flight | Runs by the clock; its stage job goes on | A Landing or Spin of its show lands from it. A Dial message: a new Dial |
| Landing | Its move ends by the clock | Playing |
| Rose | Nothing is drawn; a rose still being made is made on | An `Ambient` of its show finds it open, as below. An `Ambient` of another show: the new show at once, as in row Playing; the kept rose is let go and the new one comes as a cut when it is made. A Spin: Playing at once, without a record, also if the rose was closing |
| Nothing (start, after sleep, after a drop) | | The screen comes as on a fresh screen: complete, no move, never empty |

- **The rose comes back as build 2 shows it.** Same `ArtPart`, same made rose; `opens` False, no record, nothing moving but the rose, and its clock (`since`) starts anew with that first
  picture. So too when the record was still opening as the cover came. No song's name rises for a song that changed under the cover. A rose not made yet keeps its job: made by the
  return, it is there in the first picture; else Playing shows and the rose comes as a cut when it is made; failed, Playing stays.
- **Sleep with a cover on:** `Front.sleep` drops part and under. A wake with a request draws that one, a wake without one draws the last
  request again: a list complete with the highlight on its row, a message from its start, a code whole.
- **`after` with nothing on** goes back to the show, as in build 2; a cover has no `after`.
- **Menu over a landing, opening or closing:** the menu's post replaces the run, so the old `after` never starts. The way back is a post of the Controller.
- **The Night of a cover:** `Scene.night`, else home. Home for "starting", "looking", "loading", the setup kinds and "All bands"; a band change wears the face of its band.
- Paper screens do not crossfade with one another, covers included (`Screen`, build 2).

### 4.5 One list (rulings 3 and 4)

- `ListPart` draws `lists.rows(night, items, at, looks, head, top_room, full)`; for a question `head=(title, small)`, `top_room=46`.
- **Motion.** `at` lives in the part. The first picture has `at = sel` and is complete. Each picture: `at = motion.roll(at, sel, dt)`, `dt` from the Scene's clock,
  0 for the first picture after a rest. The part is still when `at == sel`. A post with another `sel` changes only the goal; nothing waits.
- **Rows that change.** The key of the row nearest to `at` is looked up in the new rows, and `at` moves by the difference of the two places. Gone: `at` is held
  in 0 to n-1. The Controller decides `sel`, as today (`menus.follow`, `on_rooms`).
- **Looks.** `lists.Looks` with one maker for each row that has a `look`. A maker runs on `ui-renderer`, inside the picture that first reaches the row
  (at most two a picture), and returns only what `rows` reads: `SimpleNamespace(R, ros)`. The part keeps them by `look`, so a rebuilt list makes none again. They go
  with the part. A row with a date wears `Night(View(name, code, date))`, one without wears `adapter.face(name, code, years)`, `years` from `theme.year_range`.
- No row waits for its look and none wears a stand-in. Measured on the Mac: a Night 0.6 ms, a picture of 26 bands 1.5 to 2 ms, 3.8 ms with a new look.
- A row that looks for rooms has three standing dots ("Looking..."); the list is still.

**Texts of rows.** Names of the box's own rows are written in sentence case in `menus.py`. A band or room is written as it is; `adapter.sentence`
is not called on either, so "NRBQ" stays. The box's own rows are known by their place, never by their text: a room may be called "Back".

| Row | Second line |
| --- | --- |
| Random show, Visuals, Wi-Fi, Info, Update, Restart, Shut down, Settings, Tour mode | section 9, word for word |
| This day | "Dec 23: 6 shows"; none: "No shows on Dec 23" |
| Favorites, Artist, Speaker, Back | as today's texts |
| Tapes | "9 for May 8 1977"; "Only one for this date", "No show on this date", "Not for this favorite" as today |
| Volume | "Headphone jack: 80"; in a room "Set in the Sonos app" |
| Tape | name by kind, numbered when a kind repeats; `(stars, "12 reviews")`; no rating: "Not rated", two spaces, the identifier without its first part |
| Bands of a date | "3 tapes", "1 tape" |
| Show of the day | year, two spaces, the venue; not read yet "..."; read and empty "The tape doesn't say where" |
| Favorite | "5/8/1977", two spaces, hall and town as `places.read` gives them; none: "On the road"; or the state of the copy |
| Random favorite; Save or Remove this show | "One of your 12"; date, two spaces, band |
| This box; rooms | "Headphone jack"; nothing |
| Looking, No Sonos found, Search again, Cancel and the second row of a question | nothing |

The rows of Favorites equal those of `papermoon.favorites.items` for the same facts; a test holds them together.

### 4.6 Messages (rulings 5 and 6)

`paper_lists.SAYS`: kind -> (title, small, foot lines, moon, home). The words are those of section 9; `{0}` and `{1}` stand for the names.

| Kinds | Section 9 | Names |
| --- | --- | --- |
| starting, looking, loading | Starting (three rows) | |
| switching | Changing band: the title is the band or "All bands" | band |
| didnt-load | Show didn't load; small: the date; SELECT and STOP as buttons | "May 8 1977" |
| no-speaker, no-wifi, rolled-back | Speaker not found, Wi-Fi lost, Update undone | room |
| speaker-changed, speaker-kept | Speaker changed, Couldn't switch | room, or "This box" |
| update | Update, its word without the dots, One moment | word |
| update-ok, update-failed | Up to date (up); any other last text (fallen); Press any button | word |
| see-you, right-back | Shutting down, Restarting (set) | |
| refused-shutdown, refused-restart | Refused | |
| setup-starting, setup-by-hand, setup-phone, setup-joining, setup-joined, setup-failed, setup-trying, setup-leaving | the Wi-Fi rows; by hand: the SSID as a button name | SSID |
| setup-refused | Setup refused; small: the reason | reason |
| fav-added, fav-failed | not in section 9 as messages: "Favorite added", small: how the copy goes (up); "Couldn't add it" (fallen) | hint |

- `on_update(text, final)`: not final: "update"; final and "Up to date": "update-ok"; every other final text, "Rolled back" too: "update-failed" with that text as title.
- **Time.** `t` runs from the first message with this title and moon. A new status keeps `t`, so the bus goes on. A fallen moon keeps its rest too.
- **Rest.** "fallen": still from 6.25 s. "set": `t` is held at 2.0 s, because the package keeps turning the moon behind the hill after that, and is still there.
  "up" and "work" run on for as long as they are up, 30 a second in the tiers of build 2.
- How long a message is up, and which control closes it, is the Controller's and does not change.

**Volume:** a still picture for each post; at 0 the foot is "Muted. Turn a knob.". **Info:** still; "Wi-Fi", "Address", "Version", "Hardware"; "..." until a value is known.

### 4.7 The Wi-Fi code (ruling 8)

- `Said("code", (matrix, foot))`. The part draws `messages.qr(home, [list(row) for row in matrix], foot)`: the app's rows are `bytes`, which the package cannot read.
- Foot: "Scan with your phone", from the menu "Press STOP to go back". Still at once. The words ("setup-by-hand") take its place every 6 s as today, each time from
  `t = 0`; the code comes back whole.
- Its `Screen` has no hold strip: `hold_bar` returns the code's own picture unchanged. `crossfades` is False. No picture of the code is dimmed or mixed with another.
- On the panel every square is 3 x 3 px of exactly 0x0000 or 0xFFFF. Tried at 29 squares, the size for names of 16 to 32 letters: 0 px of the card wrong.

### 4.8 Shutting down and restarting (ruling 7)

- `Screen` gets `crossfades`, `moves_tier`, `dark_after`, set for each message. "see-you" and "right-back": False, False, True. All others: as `Screen` now;
  Collecting and the Wi-Fi code: `crossfades` False. The renderer reads all three from the request already; `render.py` does not change.
- With `dark_after` the light goes when the moon is down: `_Run` gives its length at 2.0 s and the renderer does the rest, as for today's `ShutDown`.
- `Screen.request` is the Controller's own request, None for an `after`. `App.on_shown` unwraps it before both of its uses, so Restart still waits for its own first picture.
- The waits stay: power-off 2.6 s, which is the 2.0 s set and the 0.6 s fade; reboot from 1.0 s, at the latest 5.0 s. Nobody waits for the moon.
- **Refused:** `on_power` wakes the renderer with the message, as today. Awake, it replaces the setting moon at once. Asleep, the light comes with
  its first picture. Then Settings, then the screen under it, which was kept, or a fresh one if the sleep dropped it.
- An error in either message is logged; the light still goes, and the wait still ends (at 5.0 s for Restart).

### 4.9 When a paper screen fails (rulings 10 and 11)

- **A list or a question**, when it is applied or drawn, on `ui-renderer`: caught in the Scene, one line `paper: list <level> failed, today's picture is shown`
  with the traceback, and a `PlainPart` draws the request's own picture (`request.start({}).frame(0).image`) for this and every later post of the same level. `under`
  stays. The next other level tries paper again. The log has one line for each time a level is opened, not one for each turn.
- **A message, volume, info, code or Collecting**: dropped as in build 2, last picture stays, one log line of the renderer's `_fail`. The next post draws on a fresh screen.
- If today's picture fails too, the renderer's `_fail` has it. Screen trouble is today's `screens` picture and imports nothing from `papermoon`.

### 4.10 Long and unreadable names

`paper_lists.fitted(text, whole)`: `text` if `whole(text)`; else its last words go, one at a time, and "…" follows; the package's cut by the letter is left for a
single word that is wider than its place. `whole` asks the package's own measures at its smallest size (name of a row, second line, foot line, title).

- A second line with a venue keeps the package's own rule: it gives up its last parts at the commas and keeps the town.
- A title word wider than 85 px at size 11 (a band only) is cut by `letters.fit_to`: `flow_lines` would let it run off the paper.
- A name of which `letters.plain` leaves nothing (Cyrillic, Japanese): a band is its collection code, a room is "Speaker", a network is "Your network".
  A venue counts as not said. What the Controller sends to the player or the network is never touched.
- Whole at any size: every text of our own, an SSID of 32 letters of ordinary text, a room name of 32 (B10).

### 4.11 Collecting, the flight's label, names, speed

- **Collecting (ruling 9).** Looks: the bands of `collections` in their order, `order` naming band `i` where it has an entry; entries over the number of bands are left out,
  a missing one uses `collections[i]`. The lit count starts at `min(done, n - 1)`, goes up by one every 0.15 s, and never passes the loader's `done` (D-644). `count` None is drawn as 0.
  It runs on while bands load. A new post updates the part. The Nights of the bands are made with the part, once: 26 took 30 ms on the Mac.
- **Random favorite (ruling 13).** `RandomTrip.favorite: bool = field(default=False, compare=False)`, set by `_start_travel` when a favorite was drawn. `Scene._to_flight` writes
  "Random favorite" or "Random show". Today's chip does not change.
- **Names.** A cover keeps the name of its request ("Menu", also for Settings, This day and Favorites; "ListMenu" for Artist and Speaker; "Tapes", "Bands", "Confirm", "Info", "Volume",
  "Notice", "CantPlay", "Setup", "Boot", "Collecting", "ShutDown") in the health record and in the minute line. The line counts covers that move, and none that is still.
- **Hold bar.** A hold cannot start over a cover (the Controller has none there). A bar that is up when a cover is posted holds that post back as today.
- **Threads.** The Controller and `Front` fill data and queue on `ui-app`; all drawing and all state of a cover is on `ui-renderer`; nothing new runs on `ui-prebuild`.

### 4.12 Older tests and docs

Tests of `test/test_paper_stage.py` that may change, only in the lines that this build makes false:

| Test | New claim |
| --- | --- |
| `test_r2_every_screen_of_the_paper_look_is_shown_and_counted_under_todays_name` | The Loading message is a `Screen` counted as "Boot" |
| `test_r1_both_looks_post_the_same_requests` | Same class, name, fields and pictures, but for `data` and the two menus |
| `test_r12_with_no_sound_the_controller_gives_up_after_twenty_seconds_and_select_tries_again` | Can't play is the paper message. The claim that the old flight's job is cancelled stays |
| `test_r13_no_wifi_over_a_flight_and_back_lands_on_the_show` | The notice is the paper message |
| `test_r19_a_save_asked_from_a_menu_is_todays_notice_and_from_a_screen_left_is_none` | From a menu: the paper message; the name says so |

Docs: `docs/UI.md` "The menus" (both orders, the ways back), "The paper look" (the table of `KINDS`: each new entry's row in the commit that adds the entry, because an older test compares them; covers and under, `data`, failure), the decision lines;
`docs/ARCHITECTURE.md` near 50, 87, 226 to 234; `docs/CONTEXT.md` ("Not live"); `docs/CODEMAP.md` (`paper_lists.py`, the test file); `agents/IMPLEMENTATION.md`.
Decisions: GZ-D-053 (the menu), GZ-D-058 (data beside `draw`), GZ-D-059 (the screen kept under a cover), GZ-D-060 (today's picture when a list fails),
GZ-D-061 (Restart goes dark). D numbers from D-652, after a new `grep`.

## 5. Requirements

Each is proven by at least one `test_r<n>_...` in `test/test_paper_lists.py`: fake clock, no network, the panel read after `Stepped(push.PaperRenderer, 90)`,
from the Controller to the panel, unless it says another way. A sample that needs facts the app lacks is compared with what `papermoon` draws for the app's
own facts, and is listed in REPORT.md.

- **R1 Today's look is the same (rulings 1, 2).** With `look` "now" a walk through all levels and messages gives requests whose `data` is None and whose other fields and pictures
  are today's; the menu has 15 rows; no `timemachine.ui.paper*` or `papermoon` module is loaded. Existing tests and `test/reference/ui/` stay as they are.
- **R2 Data (ruling 1).** Two requests that differ only in `data` are equal and have the same `repr`. In the paper look every `Static`, `ListMenu` and `Boot` of the walk in R15 has
  data, made of tuples, texts, numbers and None only. A hand-built one without data stays foreign.
- **R3 The look is given once.** `Controller(...)` without `paper` is today's; the App passes the look it read at the start; a later change of `settings.look` changes nothing.
- **R4 The two menus (ruling 2).** The rows of menu and Settings, in order, with their second lines, equal 4.2 and 4.5. Without favorites there is no Favorites row. Muted: Volume in a
  room, Tapes with fewer than two or a band not chosen, This day with none; the knob steps over them and Select on them does nothing.
- **R5 Each row does what it did.** From Dial, Playing, Paused and the art, every row of both levels emits the same commands and enters the same state as its row in today's menu.
- **R6 Ways back (ruling 2).** Every line of the table in 4.2, with the row it lands on, and with Settings entered from each origin.
- **R7 Idle and music controls.** Each level, Tapes and Bands close after 30 s (Volume to the menu, the others as today), Info after 60 s to Settings, each timer started anew by a turn. The music controls in Settings and the menu do what they do today, on every level.
- **R8 Lists match.** S08, S08b to e, S10a to d, S11a and b, S13a, b and e, S16a to c, S22a and b, S24a, S25d, e, e2, f and h.
- **R9 The highlight rolls (ruling 3).** The first picture is complete. One row further: it moves in the next picture, arrives within 0.3 s, then no picture is pushed. A turn on the way goes on from
  where it is: `at` never jumps.
- **R10 Rows that change.** Rooms that arrive while the knob turns, venues, copies that go on, a favorite that is added or gone: the highlight stays on its row by key, is never outside the
  list, and the picture does not jump by a row. A room called "Back" or "THIS BOX" is a room.
- **R11 Looks (ruling 4).** Opening 26 artists makes at most two Nights for rows; a look is made when its row is first reached and once only, on the thread that draws; a post with the same rows makes
  none; the row wears it in that same picture. Bands wear the face of their years.
- **R12 Long lists.** 26 artists, 40 favorites, 1 tape, 60 tapes, a This day whose shows are gone (only Back), end to end; a spin of 40 clicks in one round and one by one ends on the row the Controller has.
- **R13 Texts of rows.** Every line of the table in 4.5; Favorites equal to `favorites.items`; "NRBQ" and a room "KITCHEN" stay as they are.
- **R14 Messages match (ruling 5).** S01, S01b, S02, S11c, S16d, S17, S18, S19, S21b, d to k, M01 to M14, S13c and d at their times; and every kind of 4.6 says its words of section 9, read from
  the design file by the test.
- **R15 Every state has a paper screen (ruling 12).** A walk through all states, levels, notices, setup views, update texts, both power messages: every request reaches the renderer as a
  `Screen`. The walk is checked against `LEVELS`, `SAYS` and the states named in `PRESS`, so that a new one fails it.
- **R16 Messages move and rest (ruling 6).** Fallen: pictures up to 6.25 s, then none. Up and work: still 30 a second after 60 s. A new status under the same title: the bus is where it would have been;
  another title: from its start.
- **R17 Setup.** All views from the start and from the menu; code and words swap every 6 s; the right foot line; a post while it is up loses nothing.
- **R18 The code (ruling 8).** S21a and S21c match. On the panel's packed picture every square equals the matrix (0x0000, 0xFFFF) and four squares on each side are 0xFFFF, for a 16-letter and a 32-letter name; the picture is the same
  at the first and the last moment, with no crossfade into it and no hold strip.
- **R19 Volume and Info.** S23a, S23b, S12; a turn shows in the next picture; Info fills in one value after another.
- **R20 Collecting (ruling 9).** S03, S03b, S03c; one moon more every 0.15 s, never more than `done`; `order` shorter and longer than `collections`; `count` None; a post half way goes on from what is lit.
- **R21 Good night (ruling 7).** Shut down and Restart: the moon is down at 2.0 s, the light goes next, nothing is drawn after; power-off at 2.6 s; the reboot goes after `on_shown` of its own request and
  not before 1.0 s, without it at 5.0 s; a reboot at 1.0 s leaves a valid picture.
- **R22 Refused.** Both, refused while the moon sets and when it is dark: the light and M09 or M10, then Settings on its row, then the screen the menu came from, paused.
- **R23 Random favorite (ruling 13).** The band line in flight says "Random favorite" for the row and "Random show" for the row and the hold. Two `RandomTrip`s that differ only in `favorite` are equal.
- **R24 The screen under a cover.** A menu over Dial, Playing, Paused, a flight, a landing and the rose, closed again: the very next picture is the right screen, complete, the Playing or rose part is the
  same object, no Night and no job is made. Through menu, Settings, question and message as well. If the show has changed, the new one comes.
  The rose: each case of 4.4, with the cover coming while it is open, opening, closing and not made yet. After Can't play the old flight's job is cancelled, and SELECT starts a new flight.
- **R25 Nothing is empty.** Each line of the table in 4.4: return after sleep with a list, a message and a code on; a wake without a request; a return after a drop; an `after` with nothing on. No picture is black
  or of a show that is gone.
- **R26 Saving.** From Playing and the Dial: the postmark of build 2. From the Favorites list, a menu, over another notice: the message, then back to where it came from; "Couldn't add it" falls.
- **R27 No turn is lost.** Turns posted in the same round as the opening and the closing of a menu, with and without a renderer that skips posts: the date and the row are those of the Controller.
- **R28 A list that fails (ruling 11).** `lists.rows` raises (at the first picture, in the middle of a roll, in a look): today's picture of the same ten, seven or n rows, one log line, turning and choosing work, the next level is paper again, the
  screen under it comes back. A message that raises: one line, the next post draws.
- **R29 Screen trouble (ruling 10).** With `papermoon` broken from the start the plain screen is on the panel in both looks.
- **R30 Every text fits.** With `look_at` of `tools/papermoon/check.py`: every text of 4.5 and 4.6 for a 32-letter SSID, a 32-letter room, an unknown band, the longest band and venue in the samples: nothing cut, off the side
  or touching. Longer ones are cut at a word with "…"; a name without letters the fonts have gives the word of 4.10.
- **R31 Names and counts.** Health names and tiers as today for each request of the walk; the two power messages change no tier; one minute line a minute under a busy message, none under a still list.
- **R32 Memory.** 500 openings of menu, artists, This day and Favorites leave no part, no Night and no cache growing beyond the bounds of the package's own.
- **R33 Docs.** The table in `docs/UI.md` equals `KINDS` and `AFTER`; both orders are in "The menus"; the decisions of 4.12 are there.
- **R34 Untouched.** `papermoon/`, `tools/papermoon/`, `test/reference/` as they are; of the older tests only those of 4.12 change. *Proven by V2.*
- **R35 Time.** `test/test_paper_lists.py` alone takes at most 60 s. *Proven by V1.*

## 6. Human checks (after the merge)

As the brief's table and text, on unit 1 (`tm1.local`) only. H1 lists, H2 Wi-Fi, H3 power and update, H4 speaker. REPORT.md and the pinned plan hold the commands and the way back to `stable`.

**Threats.** Names from outside (SSID, room, band, venue) are only drawn: no markup, no path, no command is made of them, and their length and script are bounded by 4.10. Log lines of
this build name the level and the kind, never a network, a room or an address. `data` is out of `repr`, so a logged request does not carry the SSID. The code holds the open setup network's name only, as
today. Nothing is stored and nothing is sent.

**Risk.** A box in the paper look that cannot be used from its menu: 4.9 is for that, and `ui_look.py now` brings today's look back. `stable` does not move before H1 to H4.

## 7. Out of scope (each absent from the diff)

- Any change under `timemachine/ui/papermoon/`, `tools/`, `test/reference/`, `timemachine/wifi/`, `updater.py`, `favorites.py`, `plans/paper-engine/`, `settings.py`, `render.py`, `push.py`, `screens.py`.
- Any older test but the five of 4.12. Any change of today's texts, rows, timers or commands. The gift box's menu (build 5).
- A list of songs (L01 to L03), new controls, a Wi-Fi code of more than 33 squares.

## 8. Defaults taken

The brief asks for no questions. Each of these is the way that changes less; the approval card lists them.

- **B1** `data` is filled only in the paper look, so today's requests stay equal in every field.
- **B2** Paper screens do not fade into one another; a list or message is there with its first picture (as build 2).
- **B3** Where section 9 has no second line, today's stays: "Back to the music", "No shows on Dec 23", "Only one for this date", "Set in the Sonos app", "2 bands".
- **B4** "This box" always says "Headphone jack". One of the package's three samples (S16b) leaves it out.
- **B5** An update that ends with "Rolled back" is a fallen moon with that title and "Press any button".
- **B6** A favorite saved from the Favorites list gives a message, "Favorite added" with the moon up, and then the list. The postmark is only for Playing and the Dial.
- **B7** The dots of "Looking..." stand still.
- **B8** Restart does not wait for the moon: if the box reboots after 1.0 s, the moon stays half set on the panel until the power goes.
- **B9** The light goes after "Be right back" too, when the moon is down. Today it stays on.
- **B10** Sonos publishes no longest room name. 32 letters are tested whole; longer ones end with "…" after a whole word.
- **B11** One word wider than its place, such as a Wi-Fi name of 32 wide letters without a space, is still cut by the letter.
- **B12** A name in a script the fonts lack: the band's code, "Speaker", or "Your network".
- **B13** Collecting without a count shows 0.
- **B14** A favorite whose venue is not known says "On the road"; a show of the day says "The tape doesn't say where".
- **B15** After Can't play or a change of band the Dial opens at its date; it does not turn there from the show before.
- **B16** The Wi-Fi code keeps its exact squares, so no hold strip is ever drawn over it.
- **B17** `papermoon/` is not changed at all, although the brief allows single lines as a last resort. If that is ever needed, the build stops for an amendment: V2 forbids it.
- **B18** The brief gives H4 no pass sentence. Ours: "The show goes on in the Office after the first change and on the jack after the second, and the messages say the right room."
