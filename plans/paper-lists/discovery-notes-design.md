# Discovery: paper-lists, design package area

Abbreviations. `D` = `/Users/drayensor/dev/gizzstream/plans/paper-engine/design`. `R` = `/Users/drayensor/dev/gizzstream`. `SPEC` = `D/SPEC-OVERHAUL.md`. `states.py` = `R/timemachine/ui/states.py`. `menus.py` = `R/timemachine/ui/menus.py`. Nothing was run or changed.

**Repo tools.** `R/tools/papermoon/` holds ports of `D/tools/{check,samples,render}.py`. `R/test/test_paper_engine.py:283-395` pins each to the design file except for the listed edits (`ALLOWED_TOOL_EDITS`), pins `tools/papermoon/data`, and pins the 111 + 12 reference pictures (`:380-385`). Changing a repo tool therefore means changing an older test, which brief L49 does not allow. Put new fit tests in `test/test_paper_lists.py`.

## Brief claims checked

| Claim | Verdict | Evidence |
| --- | --- | --- |
| R2: ten rows in that order; Settings = Visuals, Wi-Fi, Info, Update, Restart, Shut down, Back | holds (design) | SPEC:237-239; `D/tools/hands.py:810-821`, `:861-869`; `D/tools/samples.py:201-221` |
| R2: today 15 rows, 11 levels | holds | menus.py:15-17, :13 |
| R2: Month in Settings returns to the menu on the Settings row | holds | hands.py `Sub.up` `:848-854`, Settings row=8 |
| R2: D number GZ-D-053; 057 taken, 058 next | holds for what I grepped | GZ-D-047..052 and 057 used; `docs/UI.md:1197-1205` |
| Timers (menu levels 30 s, Info 60 s, Tapes/Bands 30 s) | holds | states.py:48-50, :2098-2113 |
| R4 (OV-31): artists, This day, bands, favorites wear own look, made when first reached | holds, with a note | SPEC:235-236; `lists.Looks` `D/papermoon/lists.py:65-78`; `adapter.face` `D/papermoon/adapter.py:66-70`, SPEC:241-242. Note: hands takes the years from the show list (`hands.py:977-990`); the brief says `theme`, and the brief wins |
| R5: section 9 has the text table | holds | SPEC:498-543 (copied below) |
| R5: `adapter.sentence` is for a row's name | holds (exists) | `D/papermoon/adapter.py:76-80`, called by `items` at `:89` |
| R6: a message run ends when the moon lies still; busy runs on | holds | SPEC:478, :408-409. The bus position is computed from `t` (`messages.py`: `x = 176-(t*26+70)%192`), so "same title, no new bus" means keeping `t` continuous |
| R7: moon sets 2.0 s, then light goes; power-off waits 2.6 | holds, one risk | SPEC:255, :410, :480; states.py:51. Risk: Restart may reboot from 1.0 s (`RESTART_SECONDS`, states.py:52, :2056-2062, :2114-2122), which can cut the 2.0 s moon set |
| R8: white card, 3 px, 2 above 33 squares, margin 4 | holds | SPEC:270-271; `D/papermoon/messages.py:187-204`. It is section 5.6 text; I found no OV number for it |
| R9: one moon per band, at most one per 0.15 s, never ahead (D-644) | holds | SPEC:265-266, :411; `R/docs/ARCHITECTURE.md:214` |
| R13: "Random favorite" / "Random show" on the band line in flight (5.2) | holds | SPEC:180, exact; hands.py:366, :827 ("Random show"), :956 ("Random favorite") |
| Design package paragraph: sections, `List` and classes below, `Page`, `Volume`, `Confirm`, the four code items | holds | All exist: List :737, Menu :790, Sub :848, Settings :857, ThisDay :904, Favorites :932, Artists :977, Tapes :1011, Speaker :1036, Volume :1063, Confirm :1088, Page :1110 (all in `D/tools/hands.py`); `D/papermoon/{lists,messages,favorites,adapter}.py`; `adapter.items` at `adapter.py:83` |
| Repo facts L94-97 line refs (states.py :907, :1105, :1147, :1420, :1488, :1657-:1674, :1902); only ListMenu and Collecting carry data | holds | read at those lines; states.py:320, :1677, :2001 |

## 1. Section 9 texts, in full

SPEC:498-499: "Every text on the box. Left is what goes in, in the order `title / small line / foot lines`. Button names in capitals are amber."

| When | Moon | Text | Busy/still |
| --- | --- | --- | --- |
| Starting | work | Time Machine / Connecting to Wi-Fi / This can take a minute | busy |
| Starting, after 60 s | work | Time Machine / Still looking for Wi-Fi / Check that the router is on | busy |
| Loading | work | Time Machine / Loading shows / Almost there | busy |
| Changing band | work | the band, or All bands / Getting their shows / Back in a few seconds | busy |
| Show didn't load | fallen | This show didn't load / the date / SELECT tries again / STOP goes back | still after motion |
| Speaker not found | fallen | Can't find the speaker / its name / Playing on this box instead | still |
| Wi-Fi lost | fallen | Lost the Wi-Fi / Trying again. The music comes back on its own. | still |
| Speaker changed | up | Speaker changed / its name / The music plays there now | (turning) |
| Speaker didn't change | fallen | Couldn't switch / Still playing on / its name | still |
| Update | work | Update / Checking, Updating or Restarting / One moment | busy |
| Update, results | up | Up to date / Press any button | (turning) |
| (same) | fallen | No network, or Update failed / Press any button | still |
| Update undone at start | fallen | The update was undone / The version from before is back. | still |
| Shutting down | set | See you soon / Shutting down / Unplug when it goes dark | 2.0 s, then fade |
| Restarting | set | Be right back / Restarting / Back in about a minute | 2.0 s, then fade |
| Refused | fallen | Couldn't restart, or Couldn't shut down / Run install_service.sh once | still |
| Wi-Fi setup begins | work | Wi-Fi setup / Starting / One moment | busy |
| The code | (none) | Scan with your phone; from the menu: Press STOP to go back | still |
| Or by hand | up | Join this Wi-Fi / On your phone, join / the box's network name / Then a page opens by itself | |
| Phone connected | up | Pick your Wi-Fi / on the phone | |
| Joining | work | Joining your Wi-Fi / its name / About 30 seconds | busy |
| Joined | up | Joined your Wi-Fi / its name | |
| Not joined | fallen | Couldn't join the Wi-Fi / its name / Check the password on your phone | still |
| Going back, trying the saved one | work | Reconnecting, or Trying saved Wi-Fi / About 30 seconds | busy |
| Setup refused | fallen | Couldn't start Wi-Fi setup / Run install_service.sh once, or Unplug the network cable first | still |
| Questions | list | Shut down? / The music will stop. - Restart? / Back in about a minute. - Set up Wi-Fi? / The music stops while you do. - Remove it? / Deletes the copy on this box. | list |
| Favorite | postmark | Favorite added / Copying it to this box. - or Copying an audience tape for offline. - or Copying another tape for offline. - or This one streams only. | 2.0 s |
| Favorite failed | sign | Couldn't add it | |

The busy/still column is mine, from the moon (SPEC:250-255, :408-410); the table itself has only When, Moon, Text.

**Second lines of the menu** (SPEC:532-535): "Surprise me"; "Dec 23: 6 shows"; "Hold YEAR to save a show", "1 show", "12 shows"; the band; "9 for May 8 1977", "Not for this favorite"; the room; "Headphone jack: 80"; "On: play the next show", "Off: stop at the end"; "Wi-Fi, update, power"; "Back to the music". Settings: "Full-screen art: on"; "Set up a network"; "Address and version"; "Get the latest version"; "Back in about a minute"; "Turn off safely".

**In the lists** (SPEC:537-543): Favorites: "Random favorite" / "One of your 12"; "Save this show", "Remove this show" / date and band; a favorite / "5/8/1977  Barton Hall, Ithaca, NY", "Waiting to save", "Saving 40%", "Card is full" or "Streams only". Tapes: "12 reviews" after the stars, "Not rated". Speakers: "This box" / "Headphone jack", "Looking...", "No Sonos found", "Search again". Artists: "All bands". On the Dial without a hall: the town alone. Without a town too: "Somewhere on the road" / "The tape doesn't say where", or "Venue not known" where there is less room. Info: "Wi-Fi", "Address", "Version", "Hardware", with your "Not connected", "unknown" and "...". Volume: "Turn a knob. SELECT when done.", "Muted. Turn a knob." First run: "Collecting shows", "First time only".

**Long words** (SPEC:545-558, "What happens to long words, in this order")

| Text | Sizes tried | Then |
| --- | --- | --- |
| Band line | 8, 7.5, 7 in the dark of the sky (84 px) | Its own strip of paper across the top, 7.6 to 6.8, up to 156 px. 11 of the 26 bands need the strip, and none is cut |
| Sign | 7, 6.4 (142 px) | Split into turns at the best gap; "War Memorial" stays together |
| Song | 21 to 13.5 in one line, 13.4 to 10 in two, 8.9 to 8.3 in three (150 px) | Pages that turn, split at a `>` |
| Hall on the Dial | 8.5 to 7 (150 px); the tape count gives way first | It runs on into the second line; then the campus is left out; then the hall turns its page and the town stands still |
| Chosen row | 17 to 12 in one line, 14 to 10 in two, 9.4 to 8.6 in three | "…" |
| Other rows | 9.5 to 7.25 | "…" |
| Second line of a row | 8.5 to 7 | It gives up its last parts at the commas, but keeps the town of a venue; then "…" |
| Title of a message | 19 to 15 in two lines, 15 to 11 in three (85 px) | "…" (no text of ours needs it) |
| Foot lines | 8.5 to 6.6 (148 px) | "…". A Wi-Fi name of 32 letters fits |
| Name on the postmark | wide letters 6.2, 5.8, then narrow ones 7.2 to 4.4 | Its last word goes |

SPEC:560-563, settings keys: `visuals`, `tour`, `ambient_delay_s`, `seen_dial_hint`, `brightness`, `art` keep their meaning; `accent` does nothing.

### Sections 5.4-5.7, condensed (sizes are cap heights)
- **List** (OV-30, SPEC:216-244). Words cut through the front sheet with the lamp behind; a small moon rolls down a slot. Ground `gel(0.96)`, round the chosen row `gel(0.64)`. Slot x 132-154, y 6-121; moon r 9.8 at x 143. Row 16 px; chosen 39 px, or 48 with a two-line name above a value. Chosen name x 8, `SONG` 17-12 one line, else two lines from 14, three from 9.4; 118 px wide. Other names `SONG` 9.5-7.25. Second line x 8, 13 px below the name, `TEXT` 8.5-7. In use: amber bulb 6 px after the name. Unchoosable: 80% bright, skipped. Tape rating: five paper stars 8.4 px apart, filled amber to the half star. 6-7 rows in sight. A fitting list stands still in the middle; a longer one puts the chosen row at y 23, 40, 56 (first three), 72 further on, 88 and 105 (last two). Tapes of one kind are numbered.
- **Questions:** same list with a title, `CUT` 20-15 at (7,28), one line under it, two rows from y 46, Cancel first.
- **Messages** (OV-33). Fallen (lamp 34%) = something went wrong; up and turning = all is well; up with bus = busy; setting = good night. Moon at (128,34) r 26. Title `CUT` x 6 from the top, 19-15 in two lines or 15-11 in three, 85 px. Up to three foot lines: one at y 112.5; two at 107, 119.4; three at 101.5, 113.1, 124.7. Button names amber capitals.
- **Motion** (SPEC:395-417). List covers what is left at 17 a second, one row in 0.23 s (7 pictures). Volume answers at once. Fallen moon waits 0.25, falls 0.34, two small bounces 0.9, still after 6.3 s. Bus y 65-100, 26 px/s, 7.4 s round. Moon sets 2.0 s (60 pictures), then light fades 0.6 s. Collecting one moon per 0.15 s at most. OV-43/44: a control answers in the next picture, and what a hand opens is complete in it; a change no hand made keeps the short crossfade. This day, Favorites and Settings looks are made 0.3 s after the menu opens (SPEC:439).
- **Volume:** number at (4,70), `CUT` 46, amber; lamp and 21 bulbs on a wire at y 100 follow loudness; zero: lamp off, "Muted. Turn a knob."
- **Collecting:** one moon per band, own colors when in, the one being read glows amber and turns; count 40-20 px; rows of 9 up to 27 bands, 13 up to 39, 18 beyond.
- **Info:** four pairs, names `TEXT` 7.5, values 9-7, 31 px apart from y 12.
- **Screen trouble:** no drawing on purpose.
- **Favorites** (OV-34): postmark lands on the date, flies to the band line, becomes a heart, 2.0 s; sign or Dial lines say "Favorite added" and how the copy goes; in the list the small moon waxes from the right with the copy; a favorite starts Tie-dye with a heart.

## 2. `D/tools/hands.py`
`IDLE = 30.0` (:39). `Screen` base (:329-378): turn, press, hold, idle do nothing. Hold strip drawn by `Hands` with `trip.hold(img.copy(), st, label, progress)` (:279-308). Holding YEAR on a kept show opens `Confirm(h,"Remove it?","Deletes the copy on this box.",("Cancel","Remove"),...)` (:362-375). No list or message has a title or foot except questions.

```
List(Screen)  :737-787
  init(h, origin, sel=0): at=float(sel); st = origin.night() or dial_night; fill() -> items, looks, full, head
  turn: per step, move to the next non-"dim" row; stop at the ends (all steps honoured)
  press: select/day/year -> choose(sel, name); month -> up(); stop -> back_to(origin)
  idle: still > 30 s -> back_to(origin)
  draw: at = motion.roll(at, sel, dt); fill() every picture
        rows(st, items, at, looks, full=full, head=head, top_room=46 if head else default)
Menu(List)  :790-845   keeps origin under it
  0.3 s after open, warms ThisDay, Favorites, Settings looks (:795-798)
  items (:810-821): Random show "Surprise me"
    This day "{Mon} {d}: {n} show(s)"; dim if n==0
    Favorites "Hold YEAR to save a show" | "1 show" | "{k} shows"
    Artist <band>; Tapes "{tapes} for {Mon} {d} {y}", dim if tapes<=1; Speaker <room>
    Volume "Headphone jack: {vol}" (never dim); Tour mode "On: play the next show"|"Off: stop at the end"
    Settings "Wi-Fi, update, power"; Back "Back to the music" or "" with no music
  choose (:823-845): Travel(label="Random show"), ThisDay, Favorites, Artists, Tapes, Speaker, Volume;
    Tour mode toggles in place; Settings; else back
Sub(List)  :848-854   up() -> parent(h, origin, row)  (the menu on the row it came from)
Settings(Sub)  :857-901   row=8
  Visuals "Full-screen art: on|off" (toggles in place)
  Wi-Fi "Set up a network"   (test placeholder message; no Wi-Fi question in hands)
  Info "Address and version" -> Page(info(st, Wi-Fi/Address/Version/Hardware), no time limit, -> Settings)
  Update "Get the latest version" (placeholder)
  Restart "Back in about a minute" -> Confirm("Restart?","Back in about a minute.",("Cancel","Restart"))
  Shut down "Turn off safely" -> Confirm("Shut down?","The music will stop.",("Cancel","Shut down"))
  Back ""
ThisDay(Sub)  :904-929   row=1; at most 60 rows
  (band, "{year}  {venue or 'The tape does not say where'}"), Back; each row its own Night; choose -> Travel
Favorites(Sub)  :932-974   row=2
  fav.items(kept[(night, copy_state)], (night_here, is_kept)|None, playing) -> (items, looks, full)
  missing looks -> st; sel clamped
  "Random favorite" -> Travel(label="Random favorite"); "Save this show" keeps and refills;
  "Remove this show" -> Confirm -> back to Favorites; a show -> Travel; else up
Artists(Sub)  :977-1008   row=3
  bands by name.casefold, (name, "", "on" if current), Back; NO "All bands" row; looks = Night(face(name,code,years))
  starts on current; choosing current -> back_to(origin)
  else Page(message(st_of_band, name, "", ((None,"Getting their shows"),(None,"Back in a few seconds")),"work",t), 1.6) -> Dial
Tapes(List)  :1011-1033   not a Sub: MONTH goes to origin
  Soundboard | Matrix | Audience | FM broadcast | Webcast | Recording, numbered if repeated
  value = identifier without its first dot part; first tape "on"; Back; choose -> Travel. No stars here
Speaker(Sub)  :1036-1060   row=5
  ("This box","Headphone jack"), rooms, "Search again", "Back"; current "on"; no "Looking" state
  another room -> Page(message(st,"Speaker changed","",((None,name),(None,"The music plays there now")),"up",t), 2.0) -> back_to(origin)
Volume(Screen)  :1063-1085
  turn: vol +-5 per step, 0..100; stop -> back_to(origin); select/month/day/year -> Menu(row 6); idle 30 s -> Menu row 6
  draw: messages.volume(st, vol)   (default foot "Turn a knob. SELECT when done.")
Confirm(List)  :1088-1107   origin = the screen under it
  head=(title, small) -> top_room=46; items (c,"",""); sel 0 = Cancel
  up() -> after(); choose 0 -> after(); else act(), after()  (or a Page with the refusal); idle -> back_to(origin)
Page(Screen)  :1110-1132
  after `seconds` (if not None) or any turn/press -> then(); draw paint(now - t0); keeps the previous night
back_to :1135-1146: Dial origin -> Dial (with hot); else music -> Playing; else Dial
```
`Art.press` (:689-692): month opens the Menu over play.

Calls (`D/papermoon`): `lists.rows(st, items, sel, looks=None, head=None, top_room=0.0, full=None)` (lists.py:81), items `(name, value, "on"|"dim"|"")`, value may be `(stars, text)`. `messages.message(st,title,small="",keys=(),moon="fallen",t=9.0,amber=False)` (:21); keys are `(BUTTON or None, words)`. `volume(st,v,foot=...)` (:124), `collecting(st,count,band,looks,done,t)` (:138), `info(st,pairs)` (:175), `qr(st,grid,foot)` (:187). `favorites.items(kept, here=None, playing_=None)` (favorites.py:151-176): "Random favorite" only with 2 or more kept; value separator is two spaces; "Back" last.

`adapter.items(rows, current=None, dots=0)` (adapter.py:83-97): name = `sentence(r.text)` (all-caps only is changed); `searching` gets dots; muted and searching -> "dim"; `r.text == current` -> "on"; with `stars` not None: `rest = "n reviews" + value`, value = `(stars, rest)` if reviews else `rest or "Not rated"`. So an unrated tape that has a value shows the value alone, without "Not rated".

## 3. `samples.py`: list and message states
Same in `R/tools/papermoon/samples.py`. Reference file = `R/test/reference/papermoon/screens/<name>.png` (also `D/reference/screens/`). `G` Grateful Dead May 8 1977, `K` King Gizzard, `P` Phish, `B` home ("Time Machine"). `msg(st,title,small,lines,moon,t)` = `message(st,title,small,((None,line),...),moon,t)`.

**Lists**

| Name | Call | Facts needed / flags |
| --- | --- | --- |
| S08-tape-list | rows(G,TEN,2) | numbered kind names + identifier, one "on". App must number them |
| S08b / S08c / S08d / S08e | rows(G,TAPES,1 / 0 / 2 / 3) | TAPES: Soundboard (5.0,"12 reviews") on; Matrix (3.5,"4 reviews"); Audience (0.0,"2 reviews"); Recording "Not rated  137684.sirmick"; FM broadcast (4.0,"7 reviews"); Back. Flag: `adapter.items` cannot give "Not rated  <id>" from value=id, and appends a value to "n reviews" |
| S10a / b / c | rows(G,MENU,0 / 5 / 9) | MENU: Surprise me; "Dec 23: 6 shows"; "12 shows"; "Grateful Dead"; "9 for May 8 1977"; "Living Room + Kitchen"; "Headphone jack: 80"; "Off: stop at the end"; "Wi-Fi, update, power"; "Back to the music" |
| S10d-settings | rows(G,SETTINGS,1) | section 9 second lines; Back "" |
| S11a / S11b | rows(G,A,idx("Grateful Dead" / "Karl Denson's Tiny Universe"),L) | A = "All bands" + 26 bands by casefold + Back; current "on"; looks: home for All bands and Back, `face(name,code,years)` per band (years needed) |
| S22a / S22b | rows(G,THIS_DAY,0 / 1,dress(...)) | (band, "year  venue, town") with two spaces; "2003  The tape doesn't say where"; Back; each row its band's look. Venue may be unknown in the app |
| S24a-band-pick | rows(G,[("Grateful Dead","3 tapes"),("Phish","1 tape"),("Back","")],0,dress) | app says "n TAPES" |
| S16a | rows(G,[This box "Headphone jack" on, Living Room, "Looking..." dim, Back],1) | |
| S16b | rows(G,SPEAKERS,3) | This box with value "" here (S16a/c have "Headphone jack"; follow the reference) |
| S16c | rows(G,[This box on, "No Sonos found" dim, Search again, Back],2) | |
| S25d | favorites.favorites(P,2,[(G,None),(P,None),(kg9,None)],(P,True),P) | hall, town, date per favorite; which is playing |
| S25e / S25e2 | favorites.favorites(P,1 / 2,[(G,0.4),(P,"Card is full"),(kg9,"Streams only")],None,P) | copy state as fraction or text |
| S25f | favorites.favorites(G,0,[],(G,False)) | |
| S13a / b / e | rows(G,[Cancel, Shut down / Restart / Set up],0/1/0,head=(q,note),top_room=46) | notes as section 9 |
| S25h | rows(G,[Cancel,Remove],0,head=("Remove it?","Deletes the copy on this box."),top_room=46) | |
| L01-songs | rows(...) song list | a later feature, not in scope |

**Messages, volume, info, code, collecting**

| Name | Call |
| --- | --- |
| S01-boot-wifi / S01b | msg(B,"Time Machine","",("Connecting to Wi-Fi","This can take a minute"),"work",0.5) / ("Still looking for Wi-Fi","Check that the router is on"), 1.4 |
| S02-loading | msg(B,"Time Machine","",("Loading shows","Almost there"),"work",2.2) |
| S03 / S03b / S03c | collecting(B,23412,"Widespread Panic",eight,6,0.5) / (B,48210,BANDS[12][1],all 26,12,0.5) / (B,1203,"Grateful Dead",all 26,0,0.5). Needs count, per-band order and done |
| S11c-switching | msg(K,"King Gizzard","",("Getting their shows","Back in a few seconds"),"work",0.35) |
| S16d-speaker-set | msg(G,"Speaker changed","",("Living Room + Kitchen","The music plays there now"),"up",2) |
| S23a / S23b | volume(G,80) / volume(G,0) |
| S12-info | info(G,(("Wi-Fi","Ensor Home 5G"),("Address","192.168.1.42"),("Version","gizzstream 2.0 (7669dfe)"),("Hardware","dc:a6:32:4f:19:0b"))). App labels are "IP address" and "MAC address" (menus.py:195) |
| S13c / S13d | msg(G,"See you soon","",("Shutting down","Unplug when it goes dark"),"set",1.1) / "Be right back" ("Restarting","Back in about a minute"), 0.7 |
| S17-sonos-missing | msg(G,"Can't find the speaker","",("Living Room","Playing on this box instead")) (fallen, t=9) |
| S18-fetch-failed | message(G,"This show didn't load","May 8 1977",(("SELECT","tries again"),("STOP","goes back"))) |
| S19-no-wifi | message(G,"Lost the Wi-Fi","Trying again. The music comes back on its own.") |
| S21a / S21c | qr(B,data/qr.json,"Scan with your phone" / "Press STOP to go back") |
| S21b | message(B,"Join this Wi-Fi","",((None,"On your phone, join"),("TimeMachine-AB12",""),(None,"Then a page opens by itself")),"up",1). The network name is passed as a KEY, so it is drawn bold amber |
| S21d | message(B,"Pick your Wi-Fi","on the phone",(),"up",1) |
| S21e / S21f / S21g | "Joining your Wi-Fi" ("HomeNet","About 30 seconds") work 0.6 / "Joined your Wi-Fi" ("HomeNet") up 1 / "Couldn't join the Wi-Fi" ("HomeNet","Check the password on your phone") fallen |
| S21h / S21k | message(B,"Couldn't start Wi-Fi setup","Run install_service.sh once" / "Unplug the network cable first") (text as small line, not foot) |
| S21i / S21j | msg(B,"Reconnecting","",("About 30 seconds"),"work",0.3) / "Trying saved Wi-Fi", 2.4 |
| M01-M03 | "Update" ("Checking"/"Updating"/"Restarting","One moment") work 0.5/1.4/2.2 (no ellipses) |
| M04 / M05 / M06 | "Up to date" up / "No network" fallen / "Update failed" fallen, each ("Press any button") |
| M07 | "The update was undone" ("The version from before is back.") fallen |
| M08 | "Couldn't switch" ("Still playing on","Living Room + Kitchen") fallen |
| M09 / M10 | "Couldn't restart" / "Couldn't shut down" ("Run install_service.sh once") fallen |
| M11 / M12 | "All bands" (Getting their shows, Back in a few seconds) work, st=B / "Wi-Fi setup" ("Starting","One moment") work, st=B |
| M13 / M14 | 32-letter Wi-Fi "Blue House Guest Network 5G Barn" joining, st=B / "Living Room + Kitchen + Patio" speaker lost |
| M15 / M16 / M17 | saving_playing(G,0.8,4.0,"Copying an audience tape for offline.") / saving_dial(...,"This one streams only.",hot=1) / dial(say=("Couldn't add it","")) |
| S25g / g2 / g3 | saving_playing(G,0.8,4.0,copy) / saving_dial(G,0.8,MAY77,YEARS,copy,hot=1) / playing(G,4.0,notice="Couldn't add it") |
| M18 / M19, S06g, S25i, S25j | hold strips "Screen off", "Pick a tape", "Random show", "Save show", "Remove show" |

Where `message()` takes `t` and the sample omits it, t=9 (moon at rest). Default `st` for M states is `G`.

## 4. Text fit checks
`check.py states` (`R/tools/papermoon/check.py:199-243`, design `D/tools/check.py`):
- Draws every entry of `samples.screens()` and `more()` except two moving ones. For each text line it fails on contrast < 4.5, off the side, a "…" (cut), or two lines sharing ink.
- Hold states keep only y>24 or "HOLD". List states (prefixes S08, S10, S11a/b, S16a-c, S22, S24, S25d-f, L01) keep lines with top>8 and bottom<116.
- Then, for all 26 bands, collecting and switching: cut and touching (2 px margin in x).
- Commands: `/Users/drayensor/.venvs/gizzstream/bin/python tools/papermoon/check.py states` (exit 0 = pass; also run by `test_paper_engine.py:411-447`). Picture compare: `... tools/papermoon/render.py --compare` (fails at mean difference >= 2 or >= 10 pixels differing by > 24).
- **Gap:** it checks only the sample data. It has one 32-letter Wi-Fi case (M13), one long room (M14), no unknown band among states (the `bands` mode has `SomeBandNobodyKnows`), and never sees the app's strings. The brief's L186-187 requirement needs new tests; they can reuse `look_at` and `_meet` from the repo tool.
- "Longest room name Sonos allows": I found no official limit (one search; [Sonos support article](https://support.sonos.com/en-gb/article/change-a-product-s-room-name), [community thread](https://en.community.sonos.com/controllers-software-228995/playlist-size-limitations-6805301) and other results gave no documented number). Unverified; pick a generous length and say so.

## 5. Contradictions, with the winner

| Point | Sources | Winner |
| --- | --- | --- |
| Menu order, Settings rows | SPEC, hands, samples, brief agree; today 15 rows | brief for paper; today unchanged |
| Turning several steps | hands moves all steps; menu levels today one row per detent (states.py:1754-1757); Tapes/Bands honour steps (:1109, :1151) | states.py (brief L55) |
| MONTH in Tapes | hands goes to origin; app goes back where it was opened from | states.py |
| Artists | hands has no "All bands" row and a 1.6 s test page; samples has "All bands" | states.py and samples |
| Wi-Fi, Update, Restart in hands | placeholders, no Wi-Fi question | brief and states.py |
| Restart timing | 2.0 s moon set vs reboot allowed from 1.0 s | brief R7 "wait as today"; flag the cut moon |
| Chosen name in three lines | SPEC: three from 9.4 down; `lists.py:22-35` uses three only when there is no value | code |
| Wi-Fi question note | menus.py:18-23 "Music stops while you set up Wi-Fi" vs "The music stops while you do." | paper: section 9 (R5); today: unchanged |
| Tour mode value | menus.py:45-46 "On: next show plays after" vs "On: play the next show" | section 9 for paper (inferred from R5) |
| Visuals value | menus.py "Full-screen art: On" vs "on" | section 9 |
| Restart / Info values | menus.py "Restart the Time Machine", "Wi-Fi, IP address, version" vs "Back in about a minute", "Address and version" | section 9 |
| Random favorite value | menus "Surprise me", favorites.py "One of your 12" | section 9 / package |
| This box | menus has no value; section 9 "Headphone jack" | section 9 |
| Venue and date separator | menus.py " · " (:85-92, :106-112) vs two spaces. `fit_value` (lists.py:49-62) relies on two spaces to keep the town | paper path must pass two spaces |
| Unknown venue | app "..." ; hands "does not say"; samples and SPEC "doesn't say" | section 9 |
| Info labels | "IP address"/"MAC address" vs "Address"/"Hardware" | section 9 |
| Back value with no music | menus always "Back to the music"; hands "" | open; brief L61 keeps today's |
| This day with 0 | menus "No shows on Dec 23"; hands "Dec 23: 0 shows" (dim) | open; keep today's wording |
| Tapes with 1 or 0 | menus "Only one for this date" / "No show on this date"; hands "1 for May 8 1977" | keep today's |
| SPEC:462-465 says ShowView lacks `kind` and `saved` | states.py:109-111 has both | code |

The package does not say whether the rewording of row values applies beyond messages: R5 speaks of "messages", while SPEC:532-543 is part of "every text on the box". This is a default for the approval card.

### Texts the box can show today that the section 9 table lacks
From states.py, menus.py, `screens.py` and `R/timemachine/updater.py:730-741`. List these in REPORT.md:
1. "Rolled back" as an Update result (`STATUS_TEXTS["rolled_back"]`); section 9 lists only Up to date, No network, Update failed. It is the likeliest to be missed.
2. Today's ellipsized progress "Checking...", "Updating...", "Restarting..." (table: without dots).
3. "Set in the Sonos app" (Volume muted).
4. "No show on this date", "Only one for this date" (Tapes value); "No shows on Dec 23" (This day value).
5. "{n} bands" (Artist value, menus.py:158-160).
6. Bands list: "{n} TAPES" / "1 TAPE" (states.py:1143-1147; title "Bands").
7. Tape list Back row value "Keep the current tape" (`screens.py:938`); check which the request's data carries.
8. "..." for an unknown venue in This day.
9. Today's notice "Rolled back / The last update was undone." and "Music resumes on its own" / "Can't reach the archive" (states.py:66-70), replaced by table rows.
10. "Starting setup / One moment" (table: "Wi-Fi setup / Starting / One moment"), "Press Stop to go back" (table: STOP), "Switching bands" (table: the band name as title). The boot-origin setup code has no hint; samples use "Scan with your phone".
11. "Favorite added" with no hint line (unknown hint in `SAVED_HINTS`, states.py:84-85).
12. List titles "Menu", "This day", "Favorites", "Artist", "Speaker", "Tapes": paper lists show none except questions. Collecting's "n/m" counter and "+N" markers have no paper counterpart.

## Not verified
- `D/papermoon/motion.py` (`roll`) not read; the list speed comes from SPEC:405.
- Nothing was executed, so I do not know that `check.py states` or `render.py --compare` pass today.
- The `screens.py` line numbers in item 7 and `favorites.py` in `timemachine/ui/papermoon` were not compared line for line with the design copies (test_paper_engine holds them equal, per the brief).
