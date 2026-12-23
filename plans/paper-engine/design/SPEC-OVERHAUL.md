# gizzstream overhaul: Paper Moon

From Vesper, for the gizzstream thread and for Dray. Round 3, 2026-12-23. Checked against `main` with the Favorites
build in it (`23cd9d8`).

Dray chose this direction, kept all 16 full-screen scenes on the box's own screen, and wrote "all pass" for the whole
design under the box's real knobs. What he saw is what this file describes. A few things changed after his test, all
of them small except one that he asked for; the README lists them.

## 1. How to read this

- **The code is the exact version of this text.** `papermoon/` draws every screen and every scene with numpy and
  Pillow. Where the two differ, the code wins. `tools/render.py --compare` draws all reference pictures again and
  compares them with the limits of your own tests.
- **Places** are pixels of the 160x128 screen: x to the right, y down, from the top left corner.
- **Text sizes are cap heights**: the height of a capital H, in pixels. They are not font sizes. `y` of a text is its
  baseline.
- **`gel(t)`** is a color of the show's gel: 0 is the lamp, 1 is the front sheet of paper (section 3).
- **`OV-n`** marks a ruling. The numbers are only for this file; give them your own.
- **measured** means on unit 1. Everything else about speed is a guess and says so. The numbers are in `COSTS.md`.
- `BUILD-ORDER.md` says in which steps this can land, `KEEP-CHANGE-DROP.md` what becomes of everything the box has
  now.

**The idea in one line:** the box is a small paper theatre. The record is a paper moon with one lamp behind it, every
show gets its own stage under that moon, and the moon is also the hole you fall through to go back in time.

## 2. Rules for every screen

- **OV-1. One material.** Everything is cut paper with one lamp behind it. The light comes from the upper left. A cut
  edge is a bright line one pixel wide, the sheet in front throws a soft shadow on the one behind, and a shadow is a
  deeper step of the same color, never black. A smooth fade without a cut edge is only allowed for the lamp's own
  glow.
- **OV-2. One record.** The show's record is the moon at (121, 38), 29 px in radius, on the Dial, on Playing and on
  Volume. The same record is the shutter between two pictures, the small moon in every list, the bus's wheels in "The
  drive" and the wheel that drives "The works". There is no second symbol for the box.
- **OV-3. Light says how things are.** Playing: the lamp is on. Paused: 38%. Stopped, ended, or no show on this date:
  off. Volume: as bright as the music is loud. Something went wrong: the moon has come off its string and lies on the
  ground. Shutting down: the moon sets.
- **OV-4. Nothing jumps.** What two screens share stands in the same place on both: band line, date, moon. The Dial,
  the flight and Playing are one picture that changes, not three.
- **OV-5. Ink and amber.** Words are ink, `255,243,222`, or ink mixed with the gel for second lines. Amber,
  `255,190,40`, means one thing: this is where you are, or what you are turning, pressing or using now. The only other
  use is the stars of a rating. Band accents are gone, so the rule that keeps an accent away from amber is no longer
  needed.
- **OV-6. Words are whole.** No text scrolls. Nothing is cut in the middle of a word while there is another way: first
  a smaller size, then two or three lines broken at the best place, then a page that turns over. Section 9 has the
  order for every text.
- **OV-7. Every text has a contrast of at least 4.5 to 1**, measured in the finished picture against the pixels that
  are really behind it. `tools/check.py` does this. The lowest value over the 7,158 real shows of ten bands in your
  `set_breaks.csv` is 6.1. Over 2,379 made-up shows, three for every year of all 26 bands and of one nobody knows, it
  is 5.5. Over all states of the design it is 4.8.
- **OV-8. Plain sentences.** Text is in sentence case. A word in capitals is one that is printed on the box: MONTH,
  DAY, YEAR, SELECT, PLAY, STOP. There are no chips and no abbreviations (SBD, MTX, FLAC): the sign has room to say
  it.
- **OV-9. Nothing is claimed that isn't known.** A show without a venue gets a road sign that says "On the road".
  There is no weather for a place we don't know. Weather is made from month and place. A night whose weather is on
  record gets that (`places.REAL`): so far only May 8, 1977, with its snow.
- **OV-10. Same show, same picture, on every box.** Everything comes from the collection name and the date, through
  `core.seed` (md5) and `core.Rand` (xorshift32). Nothing reads Python's `random` or the network, and only the flight
  is told which year it is now. Tie-dye also takes the song's number, and starts with a heart for a favorite. Two
  things read the band's show list as well: the bulbs and hills of the Dial, and The drive, for its next towns. They
  are the same on two boxes that have the same list.

## 3. Color and type

- **OV-11. A gel is seven colors, from the lamp to the front sheet.** It is ramped to 256 steps in OKLab
  (`core.ramp`). The last three colors are always dark, because the date and the song stand on them. A gel replaces
  the band's accent and its four palette colors. All gels are in appendix A and in `looks.py`.
- **OV-12. A band has a family of gels, one for each decade.** The show's date picks one. The Grateful Dead have four
  of their own (1960s, 1970s, 1980s, 1990s). For the other designed bands, a decade without its own gel turns the
  nearest one by 9 degrees of hue per decade, 27 at most. So 1968 and 1989 never look alike. King Gizzard goes by
  album (OV-15).
- **OV-13. A band nobody has designed for** gets a gel from a pool of twelve, turned by up to 12 degrees, and a record
  whose papers stand across the color wheel from it. All of it comes from the band's name (`looks.look_of`). The one
  constant, `look511`, was chosen because it spreads the 18 undesigned bands furthest apart. The decade turns the gel
  here too: 8 degrees for each one before or after the 2000s, 30 at most.
- **OV-14. The record's papers** are six colors plus the lamp. A designed band has two to four sets, and the show's
  date picks the set, the number of petals and how they are cut (round, point, leaf, wave, gear). The Dead family is
  always red, blue and cream.
- **OV-15. King Gizzard changes colors with each album era**, eight of them, as today. Dray was shown both ways and
  chose this one. The table is yours, `theme.ERAS`, taken over as it is (`looks.ALBUMS`); each four colors become a
  gel and a record by the rule for an owner's colors. The band keeps its own petals, points and gears, in every era.
- **OV-16. An owner's colors keep working.** `palette` and `eras` in `ui.json` still take four colors: `looks.gel_of`
  makes the seven from them (the lightest near the lamp, the last three kept dark), and `looks.record_of` the record.
  A designed band keeps its own petals. The scenes then use only the four colors themselves: half way between two of
  them such a gel is gray. A new optional field `gel` takes seven colors directly. `accent` is read and no longer
  used. Tested on 624 palettes: the lowest contrast is 7.2.

| Face in the code | File | What it sets |
| --- | --- | --- |
| `CUT` | `PaperMoonCut-Black.ttf` | The date, titles, big numbers |
| `SONG` | `PaperMoonCut-Regular.ttf` | Song names, the rows of every list |
| `TEXT` | `SofiaSansCondensed-Bold.ttf` | Venue, second lines, foot lines |
| `BOLD` | `SofiaSansCondensed-850.ttf` | In capitals: band line, sign, button names, hold strip |
| `WIDE`, `COND` | `SpecialGothicExpandedOne.ttf`, `SpecialGothicCondensedOne.ttf` | Only the postmark of a favorite |

- **OV-17. Type is set by cap height and drawn at 8 times its size** (4 times from 22 px up), then averaged down. That
  keeps the spaces between small letters even. Letters may start at quarter pixels. Do not use Pillow's hinted text at
  these sizes: it snaps every letter to a whole pixel.
- **OV-18. The font files are prepared.** `tools/fonts.py` merges overlapping outlines and removes hinting. Without
  that FreeType draws such letters 16 times over, and new words take 2 to 10 times as long. All families are under the
  SIL Open Font License. `Paper Moon Cut` is Londrina Solid with those changes; that name is reserved, so the changed
  files must not be called Londrina. The license texts are in `fonts/licenses/`.
- **OV-19. Letters the fonts don't have** are swapped or left out (`letters.plain`), so there is never an empty box.
  An accent the fonts lack is dropped, the letter stays.
- **OV-20. Dark yellow is brown.** A paper's shadow turns a little toward blue as it gets darker. Yellow and orange
  turn toward red instead, or they would go olive (`sheets.yellow`).

## 4. The stage every show gets

Sheets from back to front, on Playing. The Dial uses the same sky and moon with its own landscape.

| Sheet | Color | Where |
| --- | --- | --- |
| Sky: nested sheets with ragged holes round the lamp | `gel` 0 to 0.92 | Whole picture. The first hole is 37.5 px in radius round the moon, each next one 1.3 times as big. On the left the holes are pulled in to 18%, so the date always stands on dark paper |
| Stars, 54 | `gel(0.12)` | Above y 66, only where the sky is dark |
| The moon and its string | The record's papers; string `gel(0.95)` | (121, 38), r 29; the string from y 0 down at x 121 |
| Far land | `gel(0.54)` | Down to y 84. Low on the left, where the date is; on the right a tower may reach y 33 |
| Building and its ridge | `gel(0.80)` | Middle x 121, foot y 88 |
| Windows | `255,232,170` | On the building; unlit `gel(0.93)` |
| Front ground and trees | `gel(0.97)` | From y 90.5 down |
| Sign | `255,236,190`, letters `40,14,40` | Section 5.3 |
| Weather | Its own | From the top to y 92, never in front of the sign |

- **OV-21. The town comes from the venue line.** `places.read` splits it into hall, town and region. It knows state
  names five ways, notes in brackets, towns inside the hall's name, and empty lines. `places.building` picks one of
  ten buildings (theatre, arena, stadium, amphitheatre, festival stage, college hall, club, studio, the round one in
  Las Vegas, a road sign) and `cuts.land` one of fourteen landscapes. Checked on the 7,158 lines of your
  `set_breaks.csv`, and by Dray on the 19,360 shows of 26 bands that his box knows: 12 lines did not fit, and do
  since.
- **OV-22. Weather** is snow, leaves, petals or fireflies, from month and place (`places.weather`): none where nothing
  is known, none in places too warm for it, turned round south of the equator. 34 flakes, or 13 of the others.

## 5. The screens

Every screen of `docs/UI.md` has a reference picture with the same name in `reference/screens/`. The exact call that
draws it is in `tools/samples.py`, with the sample data your own references use.

### 5.1 Dial

**OV-23. The month is a string of lights, and the band's years are hills with the tour bus on them.** The bulbs say
which days have a show, the hills how much there is of every year, the bus where you are.

| Part | Place and size | Color | Notes |
| --- | --- | --- | --- |
| Band line | (6, 12.5), `BOLD` 8, spaced 0.5 | ink mixed with `gel(0.12)` | With a heart the line starts at x 17.5 |
| Heart of a favorite | (9.5, 8.8), r 5.2 | `255,86,88` | |
| Month and day | (5, 38.5), `CUT` 21.5 | ink; amber while turned | The day starts 6.5 px after the month |
| Year | (5, 69.5), `CUT` 27 | ink; amber while turned | "1977–79" is made smaller to fit 80 px |
| Moon | (121, 38), r 29 | the record | Unlit when there is no show |
| Far hill | y about 70 | `gel(0.62)`, unlit `gel(0.84)` | Its shape is the band's |
| Bulbs, one for each day | Day n at x 4.5 + 5.03 (n - 1), on a wire near y 76 | lit: pale; out: `gel(0.78)` | Day 8 hangs in the same place every month |
| The day you are on | On the wire, 3 px in radius | amber | With a dark middle when there is no show |
| Year hills | Stand on y 104, 2 to 13.5 px high | `gel(0.84)` | Height: 2 + 11.5 (shows / most shows) to the power 0.72. Up to 12 px from year to year, the row centered |
| Ground | From y 104 down | `gel(0.97)` | |
| Bus | On the hill of its year, 15 px long | amber, lights on | Parked and gray in a year without a show |
| Venue | (5, 113), `TEXT` 8.5 | ink | |
| Town | (5, 125), `TEXT` 8.5 | ink mixed with `gel(0.2)` | |
| Tapes or bands | Right edge x 155, y 125, `TEXT` 8 | ink mixed with `gel(0.42)` | "9 tapes" from two up. "2 bands" instead when two or more played |

- **No show:** the lamp and the bulb under you are off. The two lines say "No show this date" / "Press DAY for the
  next", or "No shows in 2001" / "Turn YEAR for more".
- **SELECT where nothing can play:** the lamp tries twice and stays off. This replaces the date that blinks twice.
- **First time:** "Turn MONTH, DAY and YEAR" / "Press SELECT to play", in place of the venue, as `seen_dial_hint`
  says.
- **Today in history:** the band line says "Today in history" for 3 s.
- **While another show plays:** the first line is the dialed hall and town. The second is the show that plays: its own
  small moon turning at (10, 121.4), r 5.2, then "May 8 1977  Dark Star" at x 19, `TEXT` 7.6.
- **Several bands loaded:** `combined` gives the years, so the hills stay put. The band line is "All bands".

### 5.2 Travel, random show, landing

**OV-24. One flight of any length.** SELECT lets the street fall away, the moon you were under opens over you, sheet
after sheet of paper streams past, and the show's moon grows out of a point of light. The sheets have the colors of
the decades you pass. The flight lasts for as long as the show needs to load. It is never shorter than 1.2 s and
nothing in it repeats visibly. There is no separate loading picture and no separate landing request (section 9,
`trip.py`).

- Band line and date stay in place. The year runs back from today to the show's year.
- A random show says "Random show" on the band line until it lands, a favorite "Random favorite".
- **OV-25.** The 20 given years of `RandomTrip` are dropped: the same flight says the same thing. Its place is kept.

### 5.3 Playing

Band line, heart, date and moon as on the Dial. Below them:

| Part | Place and size | Color | Notes |
| --- | --- | --- | --- |
| Sign | Middle y 80.5, 11 px high | above | As wide as the longest thing it has to say, 46 at least. Centered under the moon up to 70 px, else its right edge at x 157 |
| Words on the sign | `BOLD` 7 or 6.4, spaced 0.5, at most 142 px | `40,14,40` | |
| Song | x 5, last line at y 116, 120 or 121 for one, two or three lines | ink, with the lamp's glow | `SONG` 21 to 8.3 |
| The show along the foot | y 124 to 126, x 5 to 155 | played `gel` step 118, to come 190, now 22 | |

- **OV-26. The sign says the small facts in turns:** hall, the rest of a long venue line, town, kind of tape
  ("Soundboard", "Matrix", "Audience tape", "FM broadcast", "Webcast"), the room it plays in, "Lossless FLAC", "Saved
  on this box". Only what is known. Each stays 2.8 s. A Sonos room is a turn of the sign, not a status row.
- **OV-27. The song is the biggest thing after the date.** One line for as long as it can be 13.5 px or more, then two
  lines, then three. `>` in a medley is the best place to break, "the" the worst. A name that needs more than three
  lines (a whole show in one file) turns its page every 5 s.
- **OV-28. The strip is the whole show.** One slot for each song, the one that plays is 30 px long and fills up. Past
  40 songs it is one line with a mark. This replaces the "12 of 22" text and the progress bar.

| State | Lamp | Sign | Song line | Strip |
| --- | --- | --- | --- | --- |
| Playing | on | its turns | the song | fills |
| Seeking | on | "+30 sec" or "-15 sec" | "12:41 of 18:02" | follows |
| Offline | on | "Offline. Waiting." | the song | stands |
| Paused | 38%, all still | "Paused" | the song | stands |
| Stopped | off | "Stopped" | "PLAY starts over" | empty |
| End of the show | off | "The end" | "PLAY to hear it again" | full |

**OV-29. Holding a button** lays a strip of paper over the top line, y 1 to 16. It fills with amber from left to right
and says what will happen: "HOLD: RANDOM SHOW", "HOLD: PICK A TAPE", "HOLD: SAVE SHOW", "HOLD: REMOVE SHOW", "HOLD:
SCREEN OFF", "HOLD: SKIP AHEAD", "HOLD: SKIP BACK". `BOLD` 8, 7.6 or 7.2.

### 5.4 Lists

**OV-30. One list for everything:** the words are cut through the front sheet with the lamp behind them, and the small
moon rolls down its slot to the row you are on. It replaces the accent slab, `main_menu`, `list_menu` and `tape_list`.

| Part | Place and size |
| --- | --- |
| Ground | `gel(0.96)`; round the chosen row the paper is lit, `gel(0.64)` |
| Slot | x 132 to 154, y 6 to 121; the small moon 9.8 px in radius at x 143 |
| A row | 16 px high; the chosen one 39 px, or 48 with a name in two lines above a value |
| Chosen name | x 8, `SONG` 17 to 12 in one line, else two lines from 14 down, three from 9.4 down; 118 px wide |
| Other names | `SONG` 9.5 to 7.25 |
| Second line of the chosen row | x 8, 13 px below the name, `TEXT` 8.5 to 7 |
| In use | An amber bulb 6 px after the name |
| Can't be chosen | 80% bright, skipped by the knob |
| Rating of a tape | Five stars of paper, 8.4 px apart, filled with amber to the half star |

- Six to seven rows are in sight, not three. A list that fits stands still in the middle. In a longer one the chosen
  row stands at y 23, 40, 56 for the first three, at 72 further on, at 88 and 105 for the last two.
- **OV-31. A row wears its own show's colors.** In the artist list, This day, Favorites and the bands of a date the
  whole screen takes the gel of the row you are on. That is how 18 bands without a design get a face.
- **OV-32. The menu is regrouped.** No control changes. Ten rows, the things you do first: Random show, This day,
  Favorites, Artist, Tapes, Speaker, Volume, Tour mode, Settings, Back. Settings holds Visuals, Wi-Fi, Info, Update,
  Restart, Shut down, Back. Shut down is 13 clicks away, as it is today, and one press more.
- Tapes of one kind are numbered ("Soundboard 1", "Soundboard 2"), so no two rows look the same.
- A band without a date, in the artist list and while shows are collected, wears the look of midsummer in the middle
  of its years (`adapter.face`).
- **Questions** (Shut down?, Restart?, Set up Wi-Fi?, Remove it?) are the same list with a title: `CUT` 20 to 15 at
  (7, 28), one line under it, two rows from y 46 down, Cancel first.

### 5.5 Messages

**OV-33. The moon is the message.** What it does can be read across the room; the words say the rest.

| Moon | Means | Used for |
| --- | --- | --- |
| Fallen: off its string, on the ground, lamp at 34% | Something went wrong | Show didn't load, Wi-Fi lost, speaker lost, update failed or undone, restart refused |
| Up, turning | All is well | Speaker changed, Up to date, Joined, Pick your Wi-Fi |
| Up, and the bus drives by | Busy, wait | Starting, loading, changing band, joining, updating |
| Setting behind the hill, lamp going out | Good night | Shutting down, restarting |

The moon is at (128, 34), r 26. The title is `CUT` at x 6 from the top, 19 to 15 in two lines or 15 to 11 in three, 85
px wide. Up to three lines stand at the foot (one at y 112.5; two at 107 and 119.4; three at 101.5, 113.1 and 124.7),
button names in amber capitals. Section 9 has all texts.

### 5.6 The rest

- **Volume.** The number at (4, 70), `CUT` 46, amber. The lamp is as bright as the music is loud, and so are 21 bulbs
  on a wire at y 100. At zero: lamp off, "Muted. Turn a knob."
- **Collecting shows.** One moon for every band. Each lights up in its own band's colors when its shows are in; the
  one being read glows amber and turns. The count above them is as big as fits, 40 to 20 px. Rows of 9 up to 27 bands,
  13 up to 39, 18 beyond. This keeps the row of small records Dray loves and shows all 26 at once instead of a window
  of 7.
- **Info.** Four pairs, names `TEXT` 7.5, values 9 to 7, 31 px apart from y 12.
- **Wi-Fi code.** A plain white card, 3 px for each square (2 if the code is larger than 33 squares), a margin of 4
  squares all round, nothing touching it. A phone has to read it. Dray's phone has not tried this one yet.
- **Screen trouble** has no drawing here on purpose. The app keeps its own plain fallback, so that it still works when
  this code doesn't.

### 5.7 Favorites

- **OV-34. A show you keep gets its own postmark,** made from its town, its band and its date. On Playing and on the
  Dial it lands on the date, waits, flies up to the band line and is a heart from then on (2.0 s, as long as the
  notice today). The sign, or the Dial's two lines, say "Favorite added" and how the copy goes.
- In the list the small moon shows how much of the copy is here: it waxes from the right.
- A favorite starts its Tie-dye with a heart.

## 6. Full-screen art

- **OV-35. Sixteen scenes, one collection.** All are cut from paper in the show's own gel and record papers. They
  replace the 28 scenes. The list with what each one was before is in `KEEP-CHANGE-DROP.md`.

| Scene | What moves | A round takes | Made with the show's |
| --- | --- | --- | --- |
| `rose` Paper rose | Petals open from the heart, without end | 1.6 s a petal layer | gel |
| `art` Band art | The band's own pictures, outlines spreading outward | 11 s a picture | art pack, else the record |
| `tiedye` Tie-dye | Dye runs along the folds; the next pattern soaks through from its knots | 11 s a pattern, 1.7 s to soak | six folds, dealt by show and song |
| `liquid` Poured paint | Three cans, stirred: a real small flow | never repeats | inks from the record |
| `dish` Light-show dish | Cells of oil stretch, fold and snap back | never repeats | gel and its opposite |
| `drive` The drive | The tour bus on the road through this show's town and the next ones | 17 s from town to town | the real tour, up to four stops |
| `sea` Paper sea | Seven rows of waves on cranks, a boat, and something large every 21 s | 91 s for the boat to cross and come back | whale or serpent; water in the record's paper furthest from the sky, for King Gizzard the coolest |
| `works` The works | Seven gears that really mesh, the record on the wheel that drives them | hesitates every 17 s | record |
| `feathers` Feathers | Rows of feathers stream out of the record | never ends | petals |
| `scope` Oscilloscope | One bright line, four figures | 13 s a figure | petals |
| `tunnel` Paper tunnel | Frames, each turned a little from the last | never ends | petals; King Gizzard nine |
| `kaleido` Kaleidoscope | Drops that meet and part, in mirrored wedges | never repeats | petals |
| `rays` Poster rays | Four pleated fans turning against each other | never ends | petals |
| `donuts` Donuts | Donuts bobbing on strings | never ends | inks |
| `scales` Scales | Waves of color run over them | never ends | inks |
| `bounce` Bouncing icon | The band's icon, a new color at every wall, a corner every 16 s with paper thrown | 16 s to a corner | art pack's icon, else the record |

- **OV-36. The rule for a scene.** `Scene(st)` once, where `st` is the show's `Night`, then `draw(t)` for every
  picture, `t` in seconds. It gives a float32 picture of (128, 160, 3), 0 to 255.
  1. Random numbers only in `__init__`, from `Rand(st.seed ...)`, always in the same order.
  2. `draw(t)` gives the same picture for the same `t`, whatever was drawn before. Only `liquid` may break this: paint
     has a past.
  3. No Python loop over pixels. Work in whole arrays, one channel at a time, in float32, in place.
  4. `draw` takes at most 25 ms on unit 1, so that 30 a second hold. All sixteen measured between 8 and 20. What is
     slower belongs in `__init__`.
  5. Colors come from `st.R` (the gel), `st.ros.colors` (the record) and `sheets.inks_of(st)`. No scene has colors of
     its own.
  6. It must look finished in a still, with one thing to look at.

  This replaces "Adding a scene" in `docs/UI.md`: scenes no longer return a `uint8` index image and need not work as a
  square, because the record is no longer drawn by a scene. `sheets.py` holds the shared recipe. A scene says how high
  the paper stands at every point, and `Stack` (one gel) or `Inks` (several papers) does edges, shadows and light:

  ```python
  import math
  import numpy as np
  from papermoon.core import XX, YY, Rand
  from papermoon.sheets import Stack, against, ladder


  class Dunes:
      """Paper dunes that wander."""

      def __init__(self, st):
          r = Rand(st.seed % 999331 + 5)
          self.p = [r.u(0, 6.28) for _ in range(3)]
          self.s = Stack(st.R, ladder(against(st)))

      def draw(self, t):
          y = YY + 9 * np.sin(XX * 0.05 + t * 0.4 + self.p[0]) + 5 * np.sin(XX * 0.11 - t * 0.7 + self.p[1])
          return self.s.draw((5 * np.sin(y * 0.055 + 0.3 * math.sin(t * 0.2 + self.p[2])) + 0.5).astype(np.float32))
  ```

- **OV-37. Which scene comes when** (`program.py`). A song always gets the same scene, whenever the art is opened:
  1. The last song of a show, in its first 3 minutes: the show's first scene. It comes home.
  2. A word in the song's name that asks for a scene, in the first 3 minutes. An owner's `cues` are asked first.
  3. From 9 minutes on: the band's deep list, a new one every 3 minutes.
  4. Otherwise: the show's list at the song's place in the show, one further every 3 minutes.
  5. Never the scene that is on. If there is no other, it stays.

  The show's list is the band's list in an order dealt by the show. One of the band's first two scenes comes first;
  for a band without a list, any of the thirteen general ones.
- **OV-38. The art opens from the moon.** After `ambient_delay_s` without a control the record on Playing opens like a
  shutter and the scene is inside it. A new song opens the next scene the same way from the middle of the screen. A
  control closes it into the moon, and acts at once. A pause, a stop or the end closes it too. In all three moves both
  pictures stand still: a new scene shows its picture at 6.0 s, which was made ahead, and runs on from there once it
  is open.
- **OV-39. The song's name** rises on the front sheet when a new song starts, stays 6 s in all, and sinks. It has the
  same place and size as on Playing, with the strip.
- **OV-40. Art packs work as they are.** Nothing has to be converted. `stencils` are cut through the paper of Band
  art, refitted to 92 x 74 px. `sprites` of the owner's own pack are shown there too, in their own colors, first frame
  only, from 20 x 16 px up; of the built-in packs only the stencils are used. `icon` is the bouncing icon. `replace`
  keeps the built-in drawings out. The other fields (`scenes`, `count`, `lane`, `speed`, `dir`, `bob`, `gap`, `fps`,
  `wallpaper`, more `frames`) are read and no longer used: there is no stencil and no parade over other scenes any
  more. An owner's pack comes before the built-in one, not beside it.
- **OV-41. `ui.json` keeps its scene names.** `scenes` and `cues` may use the old names; `program.OLD` says what each
  became. `art: false` leaves Band art out of every list. The bouncing icon still uses the pack, as today.

## 7. Motion

- **OV-42. Every move is a function of time, not a list of frames.** `motion.py` and `trip.py` hold every length. A
  picture that comes late is left out and nothing is ever queued. At 30 a second a move has the pictures in the table;
  at 20 it has two thirds of them and lasts as long.
- **OV-43. A control answers in the next picture.** The word you turn, the row you move to, the lamp, the hold strip
  come first. The moon, the sky and the venue's words settle behind it, and a new click simply starts again from what
  is on the screen. Nothing waits for a move to end. Measured over the 121 controls of Dray's test, from the control
  to the panel: 54 ms in the middle, 83 at the slowest in 20, 107 at worst. The code has become faster since.
- **OV-44. Two ways from one picture to another.** The way into and out of the art goes through the record. Everything
  a hand opens (menu, list, Dial) is simply there in the next picture. A change that no hand made, such as a notice,
  keeps the app's short crossfade.

"Where" is what changes; the whole picture is sent every time (section 8). Strips are in `reference/anim/`.

| Move | Starts when | Where | Length, pictures at 30 | Ends | Strip |
| --- | --- | --- | --- | --- | --- |
| Reel | A knob clicks | The turned word: month and day y 15 to 41, year y 40 to 72 | 0.25 s, 8 | On the new word, a little past it and back | `dial-day` |
| Venue's words | A knob clicks | y 103 to 127 | Gone at once, back between 0.20 and 0.40 s | Full | `dial-day` |
| Moon turns over | The knob has been still for 0.2 s | The moon | 0.40 s, 12 | The new show's record. A fast spin turns it once, at the end | `dial-day`, `dial-spin` |
| Sky takes new colors | The date has another gel | Sky | 0.40 s, 12 | New gel | `dial-decade` |
| Bus drives | The year changes | The hills | 0.45 s, 14, slowing | At the new year. Nose the way it went | `dial-year` |
| Lamp on the Dial | From a show to no show, or back | Moon, sky, far hill | 0.30 s, 9 | On or off | `dial-lamp` |
| Lamp tries | SELECT where nothing plays | The same | 0.45 s, 14: twice up to 60% | Off | `dial-nothing` |
| Long hall turns its page | A hall too long for the Dial's two lines | First line | 3.2 s after the click, then every 2.8 s, a cut | Goes round | `dial-hall` |
| Taking off | SELECT, or a random show | Whole picture | Street falls 0.45 s, full speed after 0.55 s | Runs into the flight | `travel-off`, `travel-random` |
| Flight | | Whole picture | 7 sheets a second, as long as it takes, 1.2 s at least | The player reports sound | `travel-off` |
| Landing | Sound is ready | Whole picture | 2.05 s, 62: sheets slow 1.5 s, moon grows 1.3 s, town rises from 0.4 to 1.4 s, windows flicker on 1.3 to 1.6 s, song and strip 1.25 to 1.8 s | Playing, no cut | `travel-land` |
| Record turns | Playing | The moon | 16 s a turn, for ever; rings at 1, -0.5 and 0.75 of that | Pause or stop | `playing-record` |
| Sign turns | 3.5 s after Playing came up, then every 2.8 s | The sign | 0.30 s, 9 | The next line | `playing-sign` |
| Song's page | A name that needs pages | Song | Every 5 s, a cut | Goes round | `playing-pages` |
| Weather | Playing, where there is some | y 0 to 92 | For ever | Pause | `playing-snow`, `-leaves`, `-petals`, `-fireflies` |
| Pause | PLAY | Whole picture | Lamp to 38% in 0.30 s, 9; sign 0.20 s, 6 | Still: draw nothing more | `playing-pause` |
| Stop, end | STOP, or the last song ends | Whole picture | The same, to 0 | Still | `playing-stop` |
| Seek | FFwd or Rewind held | Sign, song line, strip | Sign 0.20 s, stays 1.2 s after the last step | The song is back | `playing-seek` |
| Hold | A control with a hold is down for 0.25 s | y 0 to 23 | 0.45 s, 14 | At 0.7 s it acts | `hold` |
| Favorite | YEAR held | Date, then band line; sign or two lines | 2.0 s, 60: lands 0.10, stays to 1.25, flies to 1.62, heart glows 0.28 | Heart | `favorite-playing`, `favorite-dial` |
| List | A knob clicks | Whole picture | It covers what is left at 17 a second: one row in 0.23 s, 7 | On the row | `menu-roll`, `artists-roll` |
| Copy of a favorite | Progress comes in | The small moon | As it comes | Full moon | `favorites-copy` |
| Volume | A knob clicks | Whole picture | At once | | `volume` |
| Moon falls | Something went wrong | Moon and string | Waits 0.25 s, falls 0.34, two small bounces 0.9, string swings to a stop | Still after 6.3 s | `message-fallen` |
| Bus drives by | Busy | y 65 to 100 | 26 px a second, 7.4 s a round | When the work is done | `message-work` |
| Moon sets | Shutting down, restarting | Whole picture | 2.0 s, 60 | Then the light fades, 0.6 s | `message-set` |
| Collecting | The loader reaches a band | The moons | One moon every 0.15 s at most, never ahead of the loader | The Dial | `collecting` |
| Art opens | `ambient_delay_s` without a control | Whole picture, from the moon | 0.80 s, 24 | The scene | `art-open` |
| Next scene | A new song, or 3 minutes | Whole picture, from the middle | 0.80 s, 24 | The next scene | `art-next` |
| Art closes | Any control, pause, end | Whole picture | 0.45 s, 14 | Playing | `art-close` |
| Song's name | A new song over the art | As high as the name needs, from y 81 to 95 down | Up 0.25 s, 8; stays; down 0.25; 6 s in all | Gone | `art-caption` |
| A scene | It is open | Whole picture | For ever | The next one | `scene-*` |

## 8. How it has to be drawn

- **OV-45. 30 pictures a second, whole pictures.** Measured: a whole picture goes out in 10.6 to 11.6 ms, and unit 1
  held 29.8 a second for the whole hands-on test. Boxes and changed rows are no longer needed: in this design nearly
  everything moves.
- **OV-46. One thread draws, another sends.** Between them is room for one picture. The drawing waits only while the
  last one is still on its way out, so nothing queues up. Pillow and numpy let go of Python's lock often enough for
  this. In one thread, drawing (up to 30 ms) and sending (11 to 17) would not fit in 33 ms. `tools/panel.py`, class
  `Sender`, is a small working version. `ui-renderer` stays the only thread that draws and the sender the only one
  that touches the panel.
- **OV-47. Steps for a slow moment** are 30, 20, 15 and 10 a second. `fps_cap` goes from 1 to 30, with 30 as its
  default. A file that says 20 keeps 20.
- **OV-48. Make ahead what is slow to begin.** This takes the place of pre-built frames, which are no longer needed.
  All of it runs on `ui-prebuild`:

  | What | Asked for | Used |
  | --- | --- | --- |
  | The stage of the show, its first picture and the pieces that rise: `Trip.prepare` | 0.45 s into the flight | At the landing. The landing waits for it |
  | One picture of the Dial at this show: its hills and bulbs in these colors | 1.2 s after Playing starts | When a knob is turned |
  | The next scene and its first picture | right after that; 1.8 s after a scene began to open | When the art opens or changes. Until it is ready the present picture stays |
  | The postmark | When YEAR has been held for 0.25 s | When the hold fires |
  | This day, Favorites, Settings | 0.3 s after the menu opens | One click later |

  `Trip.prepare` rests 5 ms between its steps, as your `Builder` does, so that the flight goes on evenly. The looks of
  a long list are not made ahead but one by one, when a row is first reached (`lists.Looks`). All 26 at once would
  take a fifth of a second (a guess).

- **OV-49. Two settings of Python**, once, after everything is loaded: `sys.setswitchinterval(0.0005)`, so the side
  thread gives way after half a millisecond, and `gc.collect(); gc.freeze()`, so memory is not searched through while
  a picture is due. On a stand-in with Python 3.13, while a scene was being made, the first cut the slowest pictures
  by a fifth. One search through memory took 4.5 ms there with 3,407 shows loaded: about 45 ms on the box, and more
  with all bands (a guess).
- **OV-50. Every cache has an end.** `core.Shelf` keeps the last N things and is safe for two threads. Sizes: 32 for a
  show, 48 for a gel, 240 for a face, 72 for font sizes and for pieces of a date, 8 gels.
- **OV-51. A progress update must never make a new stage.** `adapter.stage(view, now)` keeps the one that is on when
  only song, place in the show or progress changed. Making a new one once a second would cost about 70 ms each time (a
  guess).
- The panel's dither is the shipped one, 4 x 4 (`core.to565`). It works in float32, so a pixel that lies exactly
  between two steps may round the other way than in `viz.to_panel` (12 of 20,480 in a picture of noise).

## 9. From the app to the design

`papermoon/adapter.py` is the only file that knows both sides. It imports nothing from the app.

**What the app passes in.** `adapter.view(show_view, name, clean, kind)` turns a `ShowView` into a `View`. `name` is
`theme.band(...)[0]`, `clean` is `text.clean_track`. Two facts are missing in `ShowView` today: `kind` (the class from
`showdata.classify`; `sbd` and `mtx` only tell two of five apart) and whether the show plays from the copy on this box
(`saved`). Both are optional: without them the sign says less.

| Today | In the design |
| --- | --- |
| `Boot`, `Boot(collection=)` | `messages.message(home, title, "", ((None, status), (None, sub)), "work", t)`. It runs on |
| `Collecting` | `messages.collecting(home, count, band, looks, done, t)` |
| `Dial` | One `motion.Dialer` lives in `shared`. Each post with another date is one `turn(date, hot)`. `adapter.Posted` feeds it from the posts as they are |
| `Travel`, `RandomTrip`, `Landing` | One `trip.Trip`: `frame(i, land)`, `i` in twentieths of a second since SELECT, `land` the moment sound was ready or `None`. `Trip.length(land)` says when Playing takes over |
| `Spin` | `playing.playing(night, t, ...)` with `motion.sign`, `motion.lamp`, `motion.notice`, `motion.page` |
| `viz.show_scenes`, `scenes.next_scene`, `other_scene` | `program.order(code, night.seed, own, art)` once for a show, then `program.scene_for(names, n, N, title, elapsed, code, shown, own_cues)`. `None` means: stay |
| `make_scene` | `program.make(kind, night, stops)`, then `draw(6.0)`. `stops` is only for The drive: this show and the band's next seven, `[(date, venue line), ...]` in order, from the show list the app has loaded. Without it the bus stays in this show's town |
| `Opening`, `Ambient`, `Closing` | `record.through(...)` with `motion.opening` and `motion.closing`, `scene.draw(t)`, `messages.caption(...)` with `motion.named` |
| `ListMenu`, `Static` menus | `lists.rows(night, adapter.items(rows, current), at, looks)`, `at` from `motion.roll`. For bands, `looks = Looks([lambda: Night(adapter.face(name, code, years)), ...])` |
| `Static` notices | `messages.message(night, title, small, keys, moon, t)`. They move now, so they need a time: a run that ends when the moon lies still |
| `Static` volume, info, code | `messages.volume`, `messages.info`, `messages.qr` |
| `ShutDown` | `messages.message(..., "set", t)` for 2.0 s, then the light fades as today |
| `hold(text)` | `trip.hold(picture, night, text, progress)`, on a copy of the picture |
| `sleep()`, `wake()` | Unchanged |

A run at 30 a second, with your own protocol:

```python
class _DialRun:
    rate, length = 30.0, None

    def __init__(self, dialer):
        self.d, self.seen = dialer, 0

    def frame(self, i):
        step, self.seen = i + 1 - self.seen, i + 1  # pictures left out still count
        return Frame(to565(self.d.frame(step * 20 / 30)))
```

**Every text on the box.** Left is what goes in, in the order `title / small line / foot lines`. Button names in
capitals are amber.

| When | Moon | Text |
| --- | --- | --- |
| Starting | work | Time Machine / Connecting to Wi-Fi / This can take a minute |
| Starting, after 60 s | work | Time Machine / Still looking for Wi-Fi / Check that the router is on |
| Loading | work | Time Machine / Loading shows / Almost there |
| Changing band | work | the band, or All bands / Getting their shows / Back in a few seconds |
| Show didn't load | fallen | This show didn't load / the date / SELECT tries again / STOP goes back |
| Speaker not found | fallen | Can't find the speaker / its name / Playing on this box instead |
| Wi-Fi lost | fallen | Lost the Wi-Fi / Trying again. The music comes back on its own. |
| Speaker changed | up | Speaker changed / its name / The music plays there now |
| Speaker didn't change | fallen | Couldn't switch / Still playing on / its name |
| Update | work | Update / Checking, Updating or Restarting / One moment |
| Update, results | up | Up to date / Press any button |
| | fallen | No network, or Update failed / Press any button |
| Update undone at start | fallen | The update was undone / The version from before is back. |
| Shutting down | set | See you soon / Shutting down / Unplug when it goes dark |
| Restarting | set | Be right back / Restarting / Back in about a minute |
| Refused | fallen | Couldn't restart, or Couldn't shut down / Run install_service.sh once |
| Wi-Fi setup begins | work | Wi-Fi setup / Starting / One moment |
| The code | | Scan with your phone; from the menu: Press STOP to go back |
| Or by hand | up | Join this Wi-Fi / On your phone, join / the box's network name / Then a page opens by itself |
| Phone connected | up | Pick your Wi-Fi / on the phone |
| Joining | work | Joining your Wi-Fi / its name / About 30 seconds |
| Joined | up | Joined your Wi-Fi / its name |
| Not joined | fallen | Couldn't join the Wi-Fi / its name / Check the password on your phone |
| Going back, trying the saved one | work | Reconnecting, or Trying saved Wi-Fi / About 30 seconds |
| Setup refused | fallen | Couldn't start Wi-Fi setup / Run install_service.sh once, or Unplug the network cable first |
| Questions | list | Shut down? / The music will stop. - Restart? / Back in about a minute. - Set up Wi-Fi? / The music stops while you do. - Remove it? / Deletes the copy on this box. |
| Favorite | postmark | Favorite added / Copying it to this box. - or Copying an audience tape for offline. - or Copying another tape for offline. - or This one streams only. |
| Favorite failed | sign | Couldn't add it |

Second lines of the menu: "Surprise me"; "Dec 23: 6 shows"; "Hold YEAR to save a show", "1 show", "12 shows"; the
band; "9 for May 8 1977", "Not for this favorite"; the room; "Headphone jack: 80"; "On: play the next show", "Off:
stop at the end"; "Wi-Fi, update, power"; "Back to the music". Settings: "Full-screen art: on"; "Set up a network";
"Address and version"; "Get the latest version"; "Back in about a minute"; "Turn off safely".

In the lists. Favorites: "Random favorite" / "One of your 12"; "Save this show", "Remove this show" / date and band; a
favorite / "5/8/1977  Barton Hall, Ithaca, NY", "Waiting to save", "Saving 40%", "Card is full" or "Streams only".
Tapes: "12 reviews" after the stars, "Not rated". Speakers: "This box" / "Headphone jack", "Looking...", "No Sonos
found", "Search again". Artists: "All bands". On the Dial without a hall: the town alone. Without a town too:
"Somewhere on the road" / "The tape doesn't say where", or "Venue not known" where there is less room. Info: "Wi-Fi",
"Address", "Version", "Hardware", with your "Not connected", "unknown" and "...". Volume: "Turn a knob. SELECT when
done.", "Muted. Turn a knob." First run: "Collecting shows", "First time only".

**What happens to long words**, in this order:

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

**Settings.** `visuals`, `tour`, `ambient_delay_s`, `seen_dial_hint`, `brightness` and `art` keep their meaning.
`fps_cap` see OV-47. In `bands`: `name` and `years` as before, `palette`, `eras`, `scenes`, `cues` see OV-16 and
OV-41, `gel` is new, `accent` does nothing. `looks.set_own(bands)` is called once at the start, like
`theme.set_overrides`.

## 10. Places for what comes later

None of this is built. It shows that the design has room for it. The numbers in these pictures are examples.

- **OV-52. Song mode.** Pick a song from the one list (`L01-songs`: "Morning Dew", "259 versions"). Then the Dial is
  the song's: the band line is its name, the hills are its years, the bulbs its nights that month, and the count says
  "99 of 259" (`L02-song-dial`). YEAR turns through its versions. No new drawing is needed: `dial(..., label=,
  count=)`.
- **OV-53. Sets.** `View.sets` holds the first song of every set. The strip leaves a wider gap before each, and the
  sign can say "Second set" as its first turn (`View.part`, `L03-second-set`).
- **OV-54. Phone page.** Its colors come from the show that plays: `gel(0.96)` behind, ink on it, amber for what is
  on. The same date block, the same strip. Buttons are paper with the lamp behind them. Its layout is a job of its
  own.

## 11. What nobody has measured yet

- The drawing beside the sound. Every number was taken with the app stopped. Build 2 in the build order is where to
  find out, before the gift changes its look.
- Heat over an evening of full-screen art at 30 a second. `bash play.sh bench --soak 20` measures it.
- Unit 2. It has the same chip and 1 GB. The design takes 57 MB with all show lists loaded and up to 190 MB after
  hours of random use, on a stand-in with Python 3.13, not on a box.
- The Wi-Fi code on a phone.

## Appendix A. Colors

Hex, from the code. Gels run from the lamp to the front sheet.

| Gel | Worn by | 1 lamp | 2 | 3 | 4 | 5 | 6 | 7 front |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `dead60` | Grateful Dead, 1960s | FFFACE | FFD446 | FA783C | DE226E | 701484 | 2A0C56 | 0C0622 |
| `dead70` | Grateful Dead, 1970s | FFF0D6 | FFBA78 | F05448 | 96286E | 3A1C68 | 140E36 | 080718 |
| `dead80` | Grateful Dead, 1980s | FFF0F4 | FFACBE | F04880 | 921E92 | 342492 | 141052 | 07061E |
| `dead90` | Grateful Dead, 1990s | FAF8FF | BECEFF | 707AF6 | 5E32BA | 441476 | 1C0C46 | 09051C |
| `deadco` | Dead & Co | FFF6E2 | FFC474 | E05C3E | 7A2858 | 1C326C | 0C1842 | 05081A |
| `jrad` | JRAD | FCFFE0 | D0EA60 | 50BA6E | 146E78 | 302880 | 181050 | 07061E |
| `dso` | DSO | F2F8FF | 98C8FF | 487AEE | 3E32BC | 3C1476 | 1A0A42 | 08051A |
| `frost` | Phish | FAFDFF | 9CDEFF | 3E96FF | 4242DC | 48168C | 1A0C4E | 07061E |
| `ember` | Widespread Panic | FFF4D6 | FFBC54 | EE6228 | 962836 | 1E465C | 08283C | 040C1A |
| `strings` | Billy Strings | FFF6DC | FFCE74 | EE7036 | C22A34 | 5A1846 | 220E36 | 0A0618 |
| from its four colors | King Gizzard, 2010 to 2015 | FFF4DB | F0BE28 | 28A096 | BD3C1D | 651200 | 25111B | 100208 |
| from its four colors | King Gizzard, 2016 | FDF6D8 | FAD847 | F54D2E | 96143C | 680024 | 201419 | 0D0407 |
| from its four colors | King Gizzard, 2017 to 2018 | FBF6D8 | F8DF4F | 3CBE5A | 1269DA | 003172 | 0D1633 | 02041A |
| from its four colors | King Gizzard, 2019 to 2020 | EEFBDE | C3F176 | FF6E14 | 60781E | 2D3C00 | 1D1714 | 0A0504 |
| from its four colors | King Gizzard, 2021 | FDF6D8 | FDDC4C | 14C1D0 | B4308A | 610147 | 20053F | 090217 |
| from its four colors | King Gizzard, 2022 | EFFADD | C6F073 | FF6E00 | 7A3AB8 | 45186E | 171233 | 060319 |
| from its four colors | King Gizzard, 2023 | FFF4DC | FDC939 | FA561A | 8D3CB5 | 4D1367 | 220F28 | 0E0113 |
| from its four colors | King Gizzard, 2024 on | FEF5D7 | FED747 | 3CAAFF | C52E1D | 6A0300 | 08143B | 01051A |
| `flightless` | King Gizzard, if `BY_ALBUM` is off | FFFAD6 | FFDE50 | F67430 | BA244E | 3432A0 | 121A56 | 06081E |
| `canyon` | the pool | FFF2DC | FFC682 | EE7846 | AC3C48 | 60225C | 28144C | 0C081E |
| `cherry` | the pool | FFF0EC | FFA4A0 | F03E5C | A0145A | 500E56 | 220A3C | 0B051A |
| `denim` | the pool | FCFAF0 | C2DAF0 | 689ADE | 3E52AC | 3E247A | 1C1248 | 08071C |
| `harvest` | the pool | FFF8D2 | FAD65A | E69222 | A64622 | 5A223C | 261236 | 0C071A |
| `lagoon` | the pool | F6FFD6 | C4EC5A | 28BE8C | 0A748C | 163A78 | 10163E | 06081A |
| `marigold` | the pool | FFFCDC | FFE25A | FFA228 | E8503C | 8E1E66 | 38125C | 0E0724 |
| `moss` | the pool | FCFCD6 | D8DE64 | 86AE32 | 2E7A4A | 124C58 | 0E2640 | 050C1A |
| `northern` | the pool | F0FFF0 | 8CF0BE | 1EBEB4 | 146EAA | 323296 | 1C145A | 080722 |
| `orchid` | the pool | FFF4FC | FAC0E6 | DE70D2 | 8E3CC0 | 422898 | 1C165C | 080822 |
| `seaglass` | the pool | F8FFFA | B6F0DC | 5CCACA | 3C84C0 | 5A46AC | 321A70 | 0E0828 |
| `sorbet` | the pool | FFF6E2 | FFCE96 | FF887E | CE428C | 5C288C | 22145A | 0A0822 |
| `tide` | the pool | F4FFFF | 98ECF0 | 28B6DE | 1470C0 | 143C98 | 0E1C5C | 050922 |
| 1965 | the flight | FFF6C8 | FFBE32 | F65A3C | C41878 | 600C78 | 26084E | 0C051E |
| 1975 | the flight | FFF0D6 | FFBA78 | F05448 | 96286E | 3A1C68 | 140E36 | 080718 |
| 1985 | the flight | FFECF6 | FF96C8 | F63CA0 | 8228C8 | 341E96 | 160E4E | 08061C |
| 1995 | the flight | ECFFF0 | 82F0C8 | 14B4BE | 1064B4 | 28288C | 16124A | 08061C |
| 2005 | the flight | FFFAD6 | FAD650 | 96C83C | 148C6E | 0A506E | 0C2046 | 05081A |
| 2015 | the flight | F0FFFF | 78E2FF | 328CFA | 5A3CDC | 461496 | 1E0A4E | 09051C |
| 2026 | the flight | FFF4EC | FFAA82 | FA506E | B41E96 | 501496 | 1E0C50 | 09051C |

| Records of | Papers, from the rim to the lamp |
| --- | --- |
| Grateful Dead, Dead & Co, JRAD, DSO | 78163C EB233C FFECD6 285AEB FFECD6 EB233C FFF6E4 |
|  | 182278 285AEB FFECD6 EB233C FFECD6 285AEB FFF6E4 |
|  | 78163C EB233C 285AEB FFECD6 EB233C FFECD6 FFF6E4 |
|  | 182278 FFECD6 EB233C FFECD6 285AEB FFECD6 FFF6E4 |
| Phish | 1E146E FF4646 FAFAFA 2896FF FAFAFA FF4646 FFF6E4 |
|  | 183C8C 2896FF FF4646 FAFAFA 2896FF FAFAFA FFF6E4 |
| Widespread Panic | 062C36 CC3E1C FFAA32 FAE1B4 146E78 FFAA32 FFF6E4 |
|  | 461814 146E78 FAE1B4 CC3E1C FFAA32 FAE1B4 FFF6E4 |
| Billy Strings | 46101E C82828 FFECD6 1E6E6E FFECD6 F0AA3C FFF6E4 |
|  | 0A3C42 1E7874 FFECD6 C82828 F0AA3C FFECD6 FFF6E4 |
| King Gizzard, if `BY_ALBUM` is off | 142878 3CAAFF FFDE46 EB3C28 FFDE46 3CAAFF FFF6E4 |
|  | 5A143C EB3C28 FFDE46 28965A FFDE46 EB3C28 FFF6E4 |
|  | 10463C 28AA64 FFDE46 3CAAFF FFECD6 EB3C28 FFF6E4 |

The 18 bands without a design, and the gel the rule gives them (with degrees of hue turned): Allman Brothers Band
seaglass 1, Jerry Garcia Band tide 8, Osees northern 4, Railroad Earth sorbet -11, Greensky Bluegrass sorbet 0,
Tedeschi Trucks Band orchid -8, RatDog northern -11, Drive-By Truckers harvest 1, Ween lagoon -6, Little Feat denim 7,
Derek Trucks Band marigold -2, Gov't Mule cherry -6, Perpetual Groove canyon 5, Karl Denson's Tiny Universe harvest
-10, Lettuce lagoon 3, My Morning Jacket moss 7, Galactic marigold 11, Pigeons Playing Ping Pong canyon -11.

Fixed colors: ink `FFF3DE`, amber `FFBE28`, heart `FF5658`, the sign's paper `FFECBE` and its letters `280E28`, lit
windows `FFE8AA`, the lamp of every record `FFF6E4`.
