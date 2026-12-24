# Discovery: paper-lists, the menus in the controller

All paths are under `/Users/drayensor/dev/gizzstream/`. `S` = `timemachine/ui/states.py`, `M` = `timemachine/ui/menus.py`. This comes from reading only; nothing was run.

## Brief claims checked

| Claim | Verdict | Evidence |
| --- | --- | --- |
| Lists carry a picture: `Static(name, draw)` at `states.py:907,1105,1147,1420,1488,1657-1674,1902` | holds | All lines match. `:907` is CantPlay, which the brief's prose list does not name. It is a Static too |
| Only `ListMenu` (Artist, Speaker) and `Collecting` carry data | holds | `anim.py:865-880`, `:896-908` |
| `MAIN` 15 rows, `LEVELS` 11 | holds | `M:13`, `M:15-17` |
| `_row_<action>` runs a row; `main_rows` makes values and muted | holds | `S:1773-1778`; `M:60-82` |
| Volume muted in a Sonos room; Tapes under two tapes and for a band not chosen; This day with no show today | holds | `M:75`; `S:1609-1618`. "Not chosen" applies only when the menu opened over a playing screen (`S:1610`) |
| Levels close after 30 s, Info 60 s, Tapes and Bands 30 s | holds, with nuances | `S:48-50,2098-2111`. Info goes to the menu, it does not close. Volume saves and goes to the menu. Update, switching and power have no timer |
| `NOTICES`, `show_notice`; `Boot` with title for starting, updating, restarting, Wi-Fi setup | holds | `S:66-70,1413`; `S:314,1915,2055,1498`. Switching bands also uses `Boot` (`S:1964,1967`) |
| `ShutDown` 40 frames, 0.6 s fade, `SHUTDOWN_SECONDS` 2.6; Restart waits for `on_shown` of its own request | holds today (fade itself not read) | `anim.py:81`; `S:51,271-274,2053-2062`. See trap 1 |
| `SETUP_SWAP` 6 s | holds | `S:59,1584` |
| Update texts from `release.STATUS_TEXTS`, `FINAL_TEXTS` | holds | `app.py:58` |
| Favorites states waiting, saving (pct), full, streams, saved | holds | `favorites.py:291-300,517-531` |
| Controller does not know the look; `ui.json` goes into `Settings.look` | holds | `settings.py:52,205`. No `look` in `S`. The controller does receive `settings` |
| `RandomTrip` does not say it is a favorite; `_to_flight` writes "Random show" | holds | `anim.py:460-468`; `paper.py:941` |
| `Static.about` carries the save notice | holds | `anim.py:138-139`; `S:1237-1244` |
| A foreign request drops the scene; Screens do not crossfade | holds | `paper.py:1133-1139`; `render.py:520-526` |
| Ruling 1: a field "like `about`" | holds as feasible. `ui/paper.py` is 1,158 lines now | |
| Ruling 2: GZ-D-053 free to use, 057 taken, newer start at 058 | holds | Highest GZ-D is 057, highest D is 651 (`plans/paper-stage/BRIEF.md:170` gives D-652 as next free) |
| Ruling 3: `lists.rows`, `motion.roll` | exist | `papermoon/lists.py:81`, `papermoon/motion.py:149` |
| Ruling 13: needs a `RandomTrip` field out of comparisons | holds | see section 4 |

## 1. The menu machinery

**Data.**
- `MAIN` is `(name, action)` pairs (`M:15-17`). `LEVELS` is at `M:13`.
- `main_rows(band, speaker, count, iso, visuals, *, today, today_count, tour, jack, level, favorites=None, foreign=False)` builds `RowView`s (`M:60-82`). `RowView.text` is the uppercase name and is also the dispatch key.
- Muted: only `tapes`, `thisday`, `volume` (`M:75`). FAVORITES is omitted when its value is None (`M:78`).
- Facts are gathered in `_menu_facts` (`S:1607-1618`). Rows per level come from `_level_rows` (`S:1628-1641`); **its fallthrough is the confirm rows**.
- Selection: `Menus.sel[level]` is an index. `open()` clears all of them (`M:212-213`) and the default is 0 (`M:215-216`).
- `next_row` skips muted and searching rows and stops at the ends (`M:226-239`). One row per detent (`S:1754-1757`). Select, Day or Year choose (`S:2142-2144`). A muted row ignores it (`S:1776`).
- Music controls work in every level except info, update, switching, power (`S:2139,2165-2174`).

**The 15 rows.** Dispatch is `getattr(self, "_row_" + dict(menus.MAIN)[row.text])` (`S:1778`).

| Row | Handler | What it does |
| --- | --- | --- |
| ARTIST | `S:1783` | level `artist`, on the current band |
| SPEAKER | `S:1789` | starts a search, level `speaker`, on the output in use |
| RANDOM SHOW | `S:1822` to `_hold_play` `S:1171` | random trip |
| FAVORITES | `S:1723` | level `favorites`, on the first favorite |
| THIS DAY | `S:1838` | freezes `_this_day`, level `thisday`, row 0 |
| TOUR MODE | `S:1833` | flips, emits `tour`, reposts `"menu"` |
| TAPES | `S:1825` | `_open_tapes(origin, "menu")` |
| VISUALS | `S:1828` | flips, emits `visuals`, **reposts `"menu"` (hard-coded)** |
| VOLUME | `S:1872` | level `volume`; nothing on Sonos |
| INFO | `S:1894` | level `info`, emits `info` |
| WI-FI | `S:1936` | `_confirm_open("wifi")` |
| UPDATE | `S:1910` | level `update`, emits `update` |
| RESTART | `S:1930` | `_confirm_open("restart")` |
| SHUT DOWN | `S:1933` | `_confirm_open("shutdown")` |
| BACK | `S:1939` | `_menu_close` |

**Levels.** "Menu" means `_return("menu")`, which keeps `menus.sel["menu"]`, so the parent opens on the row that was chosen. "Origin" is `menus.origin`.

| Level (state) | Entered | Month | Stop | BACK row | Idle |
| --- | --- | --- | --- | --- | --- |
| `menu` | Month on dial/playing/paused (`S:2150-2155`), ambient (`S:1394`), cantplay (`S:921`); row 0 | origin | origin | origin | 30 s, origin |
| `artist` | ARTIST | menu | origin | menu | 30 s, origin |
| `speaker` | SPEAKER | menu | origin | menu | 30 s, origin |
| `thisday` | THIS DAY | menu | origin | menu | 30 s, origin |
| `favorites` | FAVORITES | menu | origin | menu | 30 s, origin |
| `confirm` | row or YEAR hold; row 0 = Cancel | `_confirm_back` | origin | Cancel: `_confirm_back` | 30 s, origin |
| `volume` | VOLUME | save, menu (also Select/Day/Year) | save, origin | none | 30 s, save, **menu** |
| `info` | INFO | any control or turn: menu | same | none | 60 s, menu |
| `update` | UPDATE | after the final text, any control: menu | same | none | none |
| `switching` | artist or speaker pick | none | none | none | none |
| `power` | Restart or Shut down confirm | none | none | none | none |

Not in `LEVELS`: `tapes` (Month, Stop, BACK, 30 s go to `TapeList.left`, which is `"menu"` or a screen; `S:1116,1124,2099`) and `bandpick` (all go to the Dial; `S:1168`).

Code: `_menu_close` `S:1759`, `_menu_back` `S:1763-1765`, timers `S:2088-2111`, `_return` `S:1422-1435`, table `S:2165-2174`.

## 2. Every list-like post, and the facts at hand

| Site | Request | What the closure has | What a paper look also needs |
| --- | --- | --- | --- |
| `S:1662-1664` menu | `Static("Menu")` | rows (name, value, kind), sel, accent | title or level id; the origin show's (band, date) for the gel (`_level_accent` `S:1643` picks the band only, never the date) |
| `S:1666` This day | `Static("Menu")` | rows (band name, "year · venue"), sel, title | per row (iso, shownum, band), parallel in `self._this_day`; BACK has none |
| `S:1668-1669` Favorites | `Static("Menu")` | rows (kind `favorite`; value holds date, venue or copy state), sel, `dot` index | per row `Item.key` and `Item.show` (band, iso) from `self._listed`; len(favorites) for the Random row. state/pct exist only inside the value string (and in `self.favorites`) |
| `S:1670-1674` confirm | `Static("Confirm")` | title, question, note, yes, sel, accent | which question; for remove the show (`self._removing`), else the origin show |
| `S:1101-1105` Tapes | `Static("Tapes")` | identifiers, sel, accent of the highlighted row, playing index, `rows` = (kind, stars, reviews) or None | `t.iso` and the row's band. Kind from the identifier when `rows` is None (`screens.py:930-939`). BACK is added inside `screens.tape_list`, not by the controller |
| `S:1141-1147` Bands | `Static("Bands")` | rows (band, "N TAPES"), sel, accent | `b.artists` and `b.iso` per row |
| `S:1677` Artist | `ListMenu` | rows with `collection`, `palette`, `scene`; sel, accent, current text | years per band for `adapter.face` (`theme.year_range`); ALL BANDS has collection `"TimeMachine"` |
| `S:1677`, `S:2001` Speaker | `ListMenu` | rows (rooms, searching, muted), sel, current | dot phase (today frame `i` of `_MenuRun`, `anim.py:883-892`). `S:2001` posts it in state `switching` |
| `S:1655-1657` Volume | `Static("Volume")` | level, accent | origin show for the gel; no rows |

Other Static posts (not lists): CantPlay `S:907`, Notice `S:1420` (title, message, hint, optional color, `about`), Setup `S:1488` (ssid or matrix, hint), Info `S:1902` (pairs from a copy of `_info`).

**"Visuals"** is not a list. It is a row that flips in place.

**Data rules.** Make the new field immutable (tuples), because the renderer thread reads it. Menu, This day and Favorites are all named `"Menu"`, so the data must say which list it is. That id (level, plus iso for tapes and bands) is also how a `Scene` knows to roll rather than start a new list. **Do not use `about` for it:** `Front._kind` treats any Static with `about` set after a paper screen as "saving" (`paper.py:1147-1150`).

## 3. Rows that change while a list is open

| List | Trigger | How the row is kept |
| --- | --- | --- |
| thisday | `on_facts` `S:1847-1855`, any date, knob=True | index; the set of rows is frozen at open, only venues change |
| speaker | `on_rooms` `S:1803-1820` | by row text; if gone or unselectable, `next_row` upward. SEARCH AGAIN resets to 0 (`S:1980-1983`). A stale search number is dropped |
| favorites | `on_favorites` `S:1680-1687`, `on_playing` `S:423`, tour `S:483`; throttled to 1/s (`S:1713-1721`, timer `S:625`) | by `Item.key` via `menus.follow` (`M:138-145`). Turns and presses act on the drawn `_listed`, not on newer rows; keep the data tied to `_listed` |
| info | `on_info` `S:1904` | no highlight |
| menu | not reposted by any worker message; only on a turn, toggle or return | index |
| tapes | frozen at open. `on_facts` does **not** redraw it, so stars stay absent if facts were unread | index |
| bandpick | `on_snapshot` `S:378-384` | by index, clamped, **not by band** |
| artist | none | index |

Knob posts are those from turns and the worker redraws. Level entry is knob=False (except the menu opened from ambient, `S:1601`).

## 4. Return paths for a Settings level

| From | Code | Today | Needed |
| --- | --- | --- | --- |
| Info (control, turn, 60 s) | `S:2085-2086`, `:2111` | `"menu"` literal | parent level |
| Update, after final text | `S:1927-1928` | `"menu"` literal | parent level |
| Wi-Fi, Restart, Shut down question: Cancel or Month | `S:1765`, `S:2035-2036`; `back="menu"` default at `S:1942`, callers `S:1931,1934,1937` | `_confirm_back` | pass the parent level. Remove passes `back` itself (`S:1229,1736`) and needs nothing |
| Visuals | `S:1831` | reposts `"menu"` | repost `self.state` |
| Refused restart/shutdown | `S:2077` `show_notice(..., "menu")` | menu | parent level. It also rewrites origin playing/ambient to paused (`S:2072-2073`), and posts via `_sink` then `renderer.wake` (`S:2075-2083`) |
| Wi-Fi setup refused or left | `S:1538,1546-1548,1590` | the Dial | unchanged (not named by ruling 2) |
| Speaker failed / done | `S:2027` / `S:2024` | `"speaker"` / origin | unchanged |

**What must become data:** one mapping per look in `menus.py` from action to its level, giving `parent(action)`. Use it at the four `"menu"` literals (`S:1928, 1942, 2077, 2086`). `menus.sel` already keeps the Settings row and the menu's Settings row, so no index bookkeeping is needed. Month in Settings works as is, because `_menu_back` returns `"menu"` for every non-confirm level.

**Places that must learn `"settings"`:**
- `menus.LEVELS` (`M:13`), used at `S:492, 533, 1424`
- `TOUR_QUIET` (`S:79-80`)
- idle tuple (`S:2104`)
- `Controller.PRESS` and `TURN` (`S:2165-2184`)
- a branch in `_level_rows` (else it draws confirm rows)
- a branch in `_post_level` (else it posts a `ListMenu`)
- `_menu_choose` (`S:1774-1778`, hard-coded `"menu"`)
- a `_row_settings`, and the `dict(menus.MAIN)` lookup

**Random.** `RandomTrip` is built only at `S:843`, inside `_start_travel` when `years` is given. Two callers give years:
- Random show: `_hold_play` (`S:1171-1179`), reached by the Play hold and the menu row. It passes no `band`.
- Random favorite: `_favorites_choose` "random" (`S:1744-1748`) to `_play_favorite` (`S:1246-1252`) to `_start_travel(..., band=band)`.

So `RandomTrip(show, years, favorite=bool(band))` with `field(default=False, compare=False)` is the smallest change (`field` is already imported in `anim.py`). Then `paper.py:941` reads it. Today's chip stays "RANDOM SHOW" for both (`anim.py:73`). A retry (`S:925-928`) passes no years, so it posts plain `Travel`.

## 5. Construction and comparisons

- `Controller(renderer, clock, lookup, settings=None, today=..., tapes_of=None, rng=None, pre_for=None, artists_of=None, pre_ahead=None, tape_rows=None, warm_for=None, facts_known=None)` (`S:167-168`).
- The only production construction is `app.py:267-271`. `app.py:261` already computes `self._paper = getattr(settings, "look", "now") == "paper"`. `app.main` is at `app.py:1371-1401`.
- **Smallest way to tell it once:** `getattr(settings, "look", "now")` in `__init__`, with no signature change. Test rigs pass a `SimpleNamespace` without `look` (`test/ui_fakes.py:256-261`, `test/test_ui_app.py:312`).
- `Static.about` is `field(default=None, compare=False, repr=False)` (`anim.py:139`). The new field should be the same, after `draw`, with a default. `test_paper_stage.py:283-284` asserts `request == Static(name, draw)`. `Dial` is not a dataclass (`__slots__`, `anim.py:358`).
- Code that compares requests:
  - `app.py:78`, `_Poster`: `Ambient == _after`
  - `render.py:524`: by type, for the crossfade
  - `paper.py:1144-1150`: by type, plus `about`
  - `S:959-964`: views, not requests
  - `test_paper_stage.py:1192-1211`: every dataclass field of both looks' posts, **including `compare=False` ones**

Menu posts have no dedupe: every `_post_level` sends.

## Traps

1. **Restart in the paper look.** `App.on_shown` forwards only `isinstance(request, Boot)` (`app.py:490-494`), and `on_shown` matches by identity `request is self._restart[0]` (`S:273`). Once messages become `paper.Screen`, the Boot is wrapped (`paper.py:1145`), so the report is lost and every reboot waits `RESTART_LATEST` (5 s) with a warning. Ruling 7 needs the wrapped request unwrapped in `ui/`.
2. **`_row_back` closes the whole menu.** The Back row in Settings should go up to the menu, as other sub-level BACK rows do (`_menu_back`). The brief names only Month here, so record this as a default.
3. **`adapter.sentence` lowercases any all-capitals string** (`papermoon/adapter.py:76-96`), and `adapter.items` applies it to every `RowView.text`. "NO SONOS FOUND" becomes "No sonos found", but section 9 says "No Sonos found". A room or band named in capitals (for example "TV") would be changed too. Ruling 5 limits it to row names.
4. **Section 9 second lines differ from today's `menus.py` values** (`SPEC-OVERHAUL.md:532-543`). Examples: "On: play the next show", "Address and version", "Back in about a minute" for Restart, "Wi-Fi, update, power" for Settings, "One of your 12", "Headphone jack" under This box, "The music stops while you do." Ruling 5 says word for word, so the paper data needs its own texts, chosen in `menus.py`, leaving today's untouched.
5. **The paper menu opens on Random show** (row 0), so Month then Select starts a trip. Today it opens Artist. This follows from ruling 2 and is not a bug.
6. **`main_rows` and `MAIN` are pinned by tests** (`test/test_this_day.py:329-375`, `test/test_ui_menus.py:286-289,643-705`, `test/test_favorites.py:3102-3121`). Keep the signature and the default order, and add the paper layout beside them.
7. **`test_paper_stage.py:1192`** ends its script with a Month press, so menu posts will differ between looks. The brief's fork table covers this change.
8. **Gift box.** No code identifies it. "Keeps the 15 rows" holds only because its `look` is `now`.

Not covered here: the drawing side (`lists.rows`, `hands.py`, `Scene` parts), and whether section 9 has a text for every message. Other discoverers have those.
