# gizzstream UI redesign: final design spec

For: the gizzstream design thread, to become `plans/ui-redesign/BRIEF.md`. From: Vesper (UI design). Date: 2026-12-13, final pass.

This supersedes the earlier 2026-12-13 package (`gizzstream-ui-design-20261213.zip`). If a later spec covers the same topic, the later one wins.

**What changed since the earlier package**

- **Controls.** A new input model (section 3), written after reading how `livemusic.py` and `controls.py` handle buttons and knobs today.
- **Menus.** Any knob scrolls, a knob click chooses, music keeps playing, and nothing needs a hold. Tapes is now a list.
- **Visualizers.** A scene engine (`gizz_viz.py`) with nine scenes. Records now vary by show, and an ambient mode fills the screen with art.
- **Motion.** 20 fps throughout, rolling date reels, a tunnel for travel, crossfades and backlight fades.

**What's in this package**

| Path | What it is |
| --- | --- |
| `SPEC.md` | This file. |
| `gizz_ui.py` | Reference renderer for every screen. **Source of truth for pixels.** |
| `gizz_viz.py` | Reference visualizer engine: palettes, scenes, record art. **Source of truth for moving art.** |
| `render_all.py` | Renders every reference screen and animation with the handoff's worst-case sample data. |
| `tools/pi_bench.py` | Times the engine on the real hardware and can play every scene on the panel. |
| `assets/fonts/` | League Gothic Regular (TTF, 22 KB), Inter Bold, SemiBold and Medium (OTF, Latin subset, about 81 KB each). |
| `assets/licenses/` | SIL OFL 1.1 for both families. |
| `reference/screens/*.png` | 46 reference screens at 160x128, panel-converted. |
| `reference/anim/*-strip.png` | Frame strips for the animations (frames stacked vertically, panel-converted). |
| `review/` | 3x previews, contact sheets, galleries, GIFs and MP4s for people. **Do not commit**: several exceed the 512 KB file limit. |

---

## 1. What has been measured

**On unit 1 (2026-12-13, stock `adafruit_rgb_display` path, pre-rendered frames)**

| Push | ms per frame | Max fps |
| --- | --- | --- |
| Record region, 76x66 | 6.7 | 173 |
| Full screen, 160x128 | 28.3 | 44 |

Dray's verdict on the still screens and both animations on the panel: "light years better".

**On a 2.3 GHz Xeon core (not the Pi)**

| Work | ms per frame |
| --- | --- |
| Any scene except Trails: draw + convert to panel bytes | 0.09 to 0.19 |
| Trails | 0.41 |
| One record spin frame (rotate, light, text, dither) | 3.2 |

**Not yet measured:** all of the second table on the Pi, and the direct push path (section 8). Assume the Pi 4 is 5 to 10x slower at the math. `tools/pi_bench.py` prints the real numbers; run it on unit 1 before fixing frame rates, and on unit 2 (which may be the 1 GB model).

**Verified in simulation:** the direct push path sends bytes identical to the stock driver's for rotation 90 and 270.

---

## 2. Visual system (GZ-D-006)

**Black base, giant condensed date, one band color, amber for whatever you're turning.**

### Palette (24-bit; every pushed pixel is dithered to RGB565, section 8)

| Token | RGB | Use |
| --- | --- | --- |
| BLACK | 0, 0, 0 | Background everywhere. |
| INK | 255, 255, 255 | Primary text. |
| MUTE | 178, 178, 192 | Secondary text: venue, values, hints, labels. |
| FAINT | 92, 92, 108 | Pending outlines. |
| OFF | 46, 46, 58 | Empty dots, empty year bars, progress track, scrollbar track. |
| AMBER | 255, 190, 40 | The reel being turned, the selected day and year, pause icon, hold bar, attention (notices, seek chip, OFFLINE), hints that say what to press. |
| Band accent | per band | Artist name, chips (black text on accent), progress fill, day dots, year bars, menu highlight, current-item marker. |

### Bands (GZ-D-007)

| Collection | Screen name | Accent | Record palette (4) | Scenes, most typical first | Year bars |
| --- | --- | --- | --- | --- | --- |
| GratefulDead | Grateful Dead | 255,64,84 | 235,35,60 / 255,236,214 / 40,90,235 / 14,16,70 | swirl, trails, oil, sunburst | 1965 to 1995 |
| DeadAndCompany | Dead & Co | 70,215,120 | 60,200,110 / 255,220,120 / 30,70,170 / 8,24,30 | swirl, oil, ripple, sunburst | 2015 to 2026 |
| JoeRussosAlmostDead | JRAD | 60,220,200 | 60,220,200 / 250,250,240 / 240,80,120 / 10,30,50 | ripple, swirl, plasma, trails | 2013 to 2026 |
| DarkStarOrchestra | DSO | 160,130,255 | 150,120,255 / 255,170,60 / 30,30,120 / 8,8,30 | oil, swirl, kaleido, sunburst | 1997 to 2026 |
| KingGizzardAndTheLizardWizard | King Gizzard | 196,255,40 | 196,255,30 / 255,110,0 / 130,20,210 / 14,8,40 | nonagon, tunnel, plasma, ripple | 2010 to 2026 |
| BillyStrings | Billy Strings | 255,100,210 | 255,90,200 / 80,230,255 / 250,230,80 / 30,10,50 | sunburst, ripple, swirl, trails | 2012 to 2026 |
| WidespreadPanic | Widespread Panic | 255,150,30 | 255,150,30 / 170,40,30 / 250,225,180 / 40,12,8 | oil, plasma, swirl, sunburst | 1986 to 2026 |
| Phish | Phish | 60,160,255 | 40,150,255 / 255,60,60 / 250,250,250 / 8,20,60 | ripple, kaleido, plasma, tunnel | 1983 to 2026 |
| *(boot, All bands)* | | 255,190,40 | NEUTRAL: 255,190,40 / 244,244,236 / 96,96,120 / 18,18,26 | swirl | |

- **Unknown bands** (Osees, Jerry Garcia Band, Allman Brothers…) get a stable accent and palette from the collection name (`band()` in `gizz_ui.py`: hue = md5(collection) mod 360, nudged away from amber), the general scene list (all eight non-band-specific scenes), and a screen name split from CamelCase. See `S06d`.
- **Year bars range:** the table for known bands; first to last year in the archive for unknown bands. If the archive knows a known band's real range, prefer that.
- **Band names appear as text only.** No logos, no band artwork. All art is generated.

### Type

| Role | Font file | Sizes (px) |
| --- | --- | --- |
| Display (dates, years, counts, menu rows, notices) | `LeagueGothic-Regular.ttf` | 58 travel year · 54 count · 42 dial reels (40/36/32 for a year range) · 40 playing year · 40/34/30 confirm question · 30 boot title, notice (24 for three lines) · 24/21/18 list rows (auto-shrink) · 24 menu rows · 23 playing month-day · 22 confirm rows |
| Track title, status line | `Inter-SemiBold.otf` | 14 |
| Venue on dial | `Inter-SemiBold.otf` | 13 |
| Secondary (venue on playing, sub-status, hints, menu values) | `Inter-Medium.otf` | 12 (menu values and the dial's now-playing title 11) |
| Labels, chips, counters | `Inter-Bold.otf` | 11 (Sonos room may drop to 10 before truncating) |

Nothing is smaller than 10 px, and only the Sonos room ever goes to 10. Display text is uppercase. Body text is sentence case.

### Grid

- Left margin 5 px for Inter text, 4 px for League Gothic. Right margin 5 px.
- **Label row:** y 0 to 13, Inter Bold 11 at y 1. Title left, count or position right.
- **Playing panel:** black from y 66 to 127.
- **Progress bar:** y 125 to 127, full width. Thickens to y 123 to 127 while seeking.

### Overflow rules (GZ-D-009). No marquee scrolling anywhere.

| Element | Rule |
| --- | --- |
| Venue on Playing | 1 line, truncate with `…`. Empty means "Venue unknown". |
| Venue on Dial | Wrap to 2 lines, truncate the second. |
| Track title | Wrap to 2 lines, truncate the second. Cleaned first (GZ-D-015). |
| Dial date | Three fixed reels (section 5, S04). A year range that doesn't fit its reel switches to one centered line at 40, 36 or 32. |
| List rows | Auto-shrink 24, 21, 18, then truncate. |
| Menu and tape rows | Name truncates at 24. Value line truncates. |
| Notice message | 2 lines at League Gothic 30, else 3 lines at 24, then truncate. |
| Sonos room | Inter Bold 11, else 10, then truncate. |
| Band name, collecting screen | Truncate. |

### Date format (GZ-D-008)

`MAY 8 1977` everywhere a date stands alone: three-letter month, no leading zero, four-digit year.

### Iconography (drawn, no bitmaps)

- **Play:** triangle (5,y+2) (5,y+12) (12,y+7), accent.
- **Pause:** two 3x11 bars at x 5 and 10, amber.
- **Stop or ended:** 9x9 square, MUTE.
- **Chips:** black Inter Bold 11 text on a filled rectangle, text inset 3 px, 12 px tall. `SBD` and `FLAC` use the accent. `+30s` and `OFFLINE` use amber.
- **Sonos:** the room name in MUTE at the right of the status row. Playing through the box's own jack shows no room.
- **MP3:** no chip. Only lossless gets a badge.

### Track title cleanup (GZ-D-015)

`clean_track()` in `gizz_ui.py`:

- Strip a leading `dNtNN` prefix, a zero-padded number, or a number equal to the track's position, when followed by a separator. `03 Chilly Water` becomes `Chilly Water`; `25 or 6 to 4` is untouched.
- Empty, `Audio Track`, `Track` or `Untitled` becomes `Track n`.
- `Set Break` and segues (`>`) stay as they are.

---

## 3. Input model (GZ-D-017, GZ-D-018)

### What makes the controls clunky today (read from the code at 7669dfe)

| Finding | Where | Effect |
| --- | --- | --- |
| Short presses wait out the hold time before acting (`sleep(button._hold_time)`). | `select_button` (hold_time 2 s), `ffwd_button`, `rewind_button` (1 s), `year_button` (0.5 s), `day_button` (0.3 s) | Select does nothing for 2 s. Skip takes 1 s. |
| Hold thresholds differ per control: 0.3, 0.5, 1 and 2 s. | `setup_buttons` | Day turns the screen off after only 0.3 s. Select needs 2 s. |
| Holds give no feedback until they fire. | all `*_longpress` | Nobody discovers them, and it's unclear when to let go. |
| Choosing a tape means holding Select while IDs scroll past, and releasing at the right moment. | `select_button_longpress` | A timing game. |
| Play/Pause fires on press, then again as a hold. | `play_pause_button` + `_longpress` | Holding for a random show pauses first. |
| The menu pauses the music, wraps around, has no timeout, and ignores the Month button while open. | `run_month_menu`, `_select_with_year_knob` | The only way out is scrolling to Cancel. |
| The menu reads the Year knob's absolute steps, which are clamped to the year bounds. | `_select_with_year_knob`, `twist_knob` | Scrolling can hit an invisible wall. |
| Shutdown and Restart run on one Select, next to each other, in a wrapping list. | `run_month_menu` | One slip powers the box off. |
| Info blocks for 10 s. Handlers block on `player.play()`. | `run_month_menu`, `play_pause_button` | The box feels frozen. |
| Encoders are cheap and read in Python (`gpiozero.RotaryEncoder`). | `setup_knobs` | Expect an occasional missed or reversed step. Pressing a knob can also turn it one detent. |

### Rules

**R1. Every input shows on screen within 100 ms.** Handlers never sleep and never wait on the player or the network. They post an event and return. Player and network work runs on a worker.

**R2. Press or release, never a delay.**

| Control | Hold action? | Short press fires on |
| --- | --- | --- |
| Stop, Month, Year | No | Press-down |
| Select, Play/Pause, Day, FFwd, Rew | Yes | Release, if released before 0.7 s |

- The hold action fires at 0.7 s, once. FFwd and Rew repeat while held (first seek at 0.7 s, then as fast as the player accepts, no faster than every 0.5 s).
- After a hold has fired, the release does nothing.

**R3. One hold threshold: 0.7 s for every control.**

**R4. The hold bar (Ref `S06g-hold`, anim A16).** From 0.25 s into a press on a control that has a hold action, a bar takes over the top of the screen and fills until 0.7 s:

- Black from y 0 to 16. Label in Inter Bold 11 amber at (5,1). Bar at y 14 to 16: track OFF, fill AMBER, width = 159 × progress.
- Labels: `HOLD: RANDOM SHOW` (Play), `HOLD: PICK A TAPE` (Select), `HOLD: SCREEN OFF` (Day), `HOLD: SKIP AHEAD` (FFwd), `HOLD: SKIP BACK` (Rew).
- Letting go before it fills cancels the hold and does the short press.
- Select hold on a date with one tape or none shows no bar and acts as a short press.

**R5. A hold is a shortcut, never the only way.** Random show and Tapes are also in the Menu. Seeking and screen-off are the two exceptions.

**R6. Press guard for knobs.** Pressing a knob can turn it. When a knob is pressed:

- Any step from that knob in the previous 150 ms is undone.
- Steps from that knob are ignored while it's down and for 150 ms after release.

**R7. Knob steps.**

- One detent is one step, everywhere.
- A lone reverse step arriving within 60 ms of a forward step is dropped.
- Menus keep their own position from step deltas. They never read or clamp against the date knobs' absolute steps. Save the date knobs' steps when a menu opens and restore them when it closes, as today.

**R8. Debounce.** Give every button a 30 ms bounce time. Ignore a second press of the same button within 120 ms.

**R9. Optimistic screen, coalesced commands.**

- Play/Pause flips the icon and the record at once.
- FFwd and Rew update the counter, the title (known from the playlist) and the progress bar at once. Rapid presses add up on screen, and the player gets one jump to the target track rather than a queue of nexts.
- The screen reconciles with the player within 2 s (Sonos can lag). If the player disagrees after 3 s, show the truth.

**R10. Who swallows a press.**

- Waking from sleep: the control only wakes the screen.
- Dismissing a notice: the control only dismisses.
- Ambient mode: the control **acts**, and the info comes back.

**R11. A press belongs to the screen it started on.** If the screen changes between press-down and release, the release is ignored. This stops the Select that chose a menu row from also loading a show.

**R12. Select never restarts what's already playing.** If the dialled date and tape are the ones playing, Select on the Dial just returns to Playing. Stop then Play is how to start a show over (`player.stop()` already resets the playlist).

**R13. Menus don't touch the music.** Opening a menu no longer pauses playback.

---

## 4. Controls and navigation

### Global controls

| Control | Turn | Press | Hold (0.7 s) |
| --- | --- | --- | --- |
| Month knob | Month | **Menu**: open. In a menu: back one level; at the top: close. | Unused |
| Day knob | Day, skipping days with no show | Next show (another tape that date, else the next date with a show) | Screen off |
| Year knob | Year | Today in history. Pressed again on today's date: the next year with a show on this date. | Unused |
| Select | | Play the dialled date | Tapes for the dialled date |
| Play/Pause | | Toggle | Random show |
| Stop | | Stop. In a menu: close the menu, music untouched. | Unused |
| FFwd / Rew | | Next / previous track. Rew on track 1 restarts it. | Seek +30 s / −15 s, repeating |

In menus, all three knobs scroll, and pressing the Day or Year knob chooses (section 4, Menu system).

**GZ-D-014:** upstream leftovers have no screens and are removed from the UI: Stop hold "Update code", Menu > "Update code", Month hold 78 RPM, Year hold "IP:9090", Bluetooth, Plex, calibrate. If the cleanup build hasn't removed the handlers yet, they must draw nothing.

### Screen flow

```
power on -> S01 Boot -> S02 Loading -> (first run or new band: S03 Collecting) -> S04 Dial
S04 Dial --Select--> S05 Travel --audio starts--> Landing -> S06 Playing
S06 Playing --any date knob--> S04 Dial (footer shows what's playing)
S04 Dial --30 s idle while a show plays--> S06 Playing (dialled date resets to the playing show)
S06 Playing --45 s idle, Visuals on--> S20 Ambient --any control--> acts, back to S06 (or S04 / S10)
any screen --Month press--> S10 Menu --Month / Stop / Back / 30 s idle--> the screen it came from
```

The Dial doesn't time out when nothing is playing.

### Menu system (GZ-D-012)

- **Open:** Month press, from any screen except notices and confirms. The menu opens on its first row.
- **Move:** turn **any** knob, one row per detent. The list stops at both ends, with no wraparound: spin either way and you hit a wall, the top row or `BACK`. Muted rows and the searching row are skipped.
- **Choose:** Select, or press the Day or Year knob. Choosing acts on press-down.
- **Back:** Month press goes back one level, and closes from the top level. Every list ends with `BACK`. It is last, never first, so a quick press can't throw you out.
- **Close:** Stop closes the menu from any level. So does 30 s with no input. Closing returns to the screen the menu came from.
- **Music:** keeps playing. Play/Pause, FFwd and Rew work normally and leave the menu open.
- **Highlight:** the selected row fills with the band accent, black text, black chevron at the right. The current item (current artist, speaker or tape) shows in accent text with a 6 px accent dot.
- **Position:** `n/total` top right. When the list is longer than the window, a 2 px scrollbar at x 158 to 159: track OFF, thumb MUTE.
- **Scrolling** keeps the selection in the second visible row where possible (`top = clamp(sel − 1)`).
- **Live lists** (Speaker): rows are added in discovery order and never re-sorted while open. The highlight stays on the same item, not the same position.

---

## 5. Every state

Coordinates are summarised here; `gizz_ui.py` has every value. "Ref" names the reference PNG.

### S01 Boot / waiting for network (Ref `S01-boot-wifi`, `S01b-boot-wifi-slow`)

- **Backlight:** off until the first frame is on the panel, then fades in over 0.4 s (A10). No flash of garbage at power-on.
- **Layout:** the NEUTRAL swirl record at center (136,34) r 50, spinning (A4). `TIME` / `MACHINE` in League Gothic 30, baselines y 30 and 62, x 4. Black panel from y 66. Status Inter SemiBold 14 at (5,72): "Connecting to Wi-Fi". Sub Inter Medium 12 MUTE at (5,90): "This can take a minute".
- **After 60 s:** status "Still looking for Wi-Fi", sub "Check that the router is on".
- **Out:** straight to S02. The record keeps spinning without a restart.

### S02 Loading (Ref `S02-loading`)

- Same as S01 with status "Loading shows" and sub "Almost there".
- **Out:** S03 if show lists must be downloaded, else S04.

### S03 Collecting shows: first run or new band (Ref `S03-collecting`, anim A5)

- **Label row:** "COLLECTING SHOWS" left, `k/n` right.
- **Count:** League Gothic 54, baseline y 66. Show dates collected so far, summed over bands, with a thousands comma. It updates as each band finishes. If no count is available, show `k/n` alone.
- **Band:** current band's screen name, Inter SemiBold 14 at (5,72). "First time only", Inter Medium 12 MUTE at (5,88).
- **Mini records:** row at cy 114, step = min(19, 150 // n), first at cx 14, radius 8, each in its band's first scene and palette.
  - Done: still.
  - Current: spinning inside a 1 px white ring of radius 11.
  - Pending: 1 px FAINT circle of radius 8.
- **Out:** S04 when done.

### S04 Dial: browsing (Ref `S04a` to `S04f`, `S04b2`, `S15`)

**Label row**

- Artist name in accent, left.
- Right: `n TAPES` (MUTE) when the dialled date has more than one tape.
- After a Year press: "TODAY IN HISTORY" in amber replaces the artist name for 3 s, and the tapes count hides.

**Date reels (GZ-D-019)**

- Three fixed reels at League Gothic 42, baseline y 50, clipped to y 17 to 52:

| Reel | x | Width | Alignment |
| --- | --- | --- | --- |
| Month | 3 | 52 | right |
| Day | 60 | 31 | centered |
| Year | 96 | 61 | left |

- The reels never move, so nothing shifts sideways while turning.
- The reel being turned is amber; the others are INK. Amber holds 1.5 s after the last detent.
- **Roll (A12):** on each detent the old value rolls out and the new one rolls in over 3 frames at 20 fps (0.15 s). Turning forward, the new value comes up from below.
- A new detent during a roll snaps to the new value and starts its roll. Rolls never queue.
- Detents less than 100 ms apart skip the roll and draw the value directly.
- A year range (`1977–79`, S15) that doesn't fit the year reel draws the whole date as one centered line, shrunk to fit, with no roll.

**While a knob is moving:** the venue area stays blank until 250 ms after the last detent (`settled=False`). Dots and bars update on every detent.

**Venue area (y 57 to 87)**

| Case | Line 1 | Line 2 |
| --- | --- | --- |
| Has a show | Venue, Inter SemiBold 13 at (5,57), wrap 2 lines (line height 15) | |
| No show that date | "No show this date" MUTE | "Press DAY for the next" AMBER |
| No shows that whole year | "No shows in YYYY" MUTE | "Turn YEAR for more" AMBER |
| First run (until the first successful Select ever) | `MONTH` `DAY` `YEAR` in amber Inter Bold 11, centered under each reel at y 54 | "then press SELECT to play" Inter Medium 12 at (5,70) |

- First-run state persists in the UI state file (section 9), key `seen_dial_hint`.
- **Select on a date with no show:** blink the amber hint line twice, 150 ms off and 150 ms on.

**Day dots (y 91 to 98):** one per day in the month (month length and leap years respected), x = 3 + (day − 1) × 5.

- Show that day: 3x3 accent square at y 94 to 96.
- No show: 3x3 OFF square.
- Dialled day: 5x8 box (x−1 to x+3, y 91 to 98), filled amber if it has a show, amber outline if not.

**Footer (y 101 to 127), context-sensitive (GZ-D-011)**

- **Year bars:** shown when nothing is playing, or for 2 s after any Year detent.
  - One bar per year across x 5 to 155, baseline y 124, height = round(19 × count / max), at least 1 px.
  - Dialled year amber; years with shows accent; years without OFF.
- **Now playing:** shown when a show is playing (except the 2 s after a Year detent).
  - Play triangle at x 5, y 107 to 117, in the playing band's accent.
  - `MAY 8 1977` in Inter Bold 11 at (17,105), then the cleaned track title in Inter Medium 11 MUTE, truncated.
  - Progress bar at y 125 to 127.

**Out**

- Select: S05 (or back to S06 if this show is already playing, R12).
- 30 s idle while a show plays: crossfade to S06, and the dialled date resets to the playing show.

### S05 Fetching a show: Travel (Ref `S05-travel`, anims A2 and A3, GZ-D-010)

- **Trigger:** Select, Day press onto a show with no audio loaded, or a tape chosen in S08.
- **Background:** the `tunnel` scene in the show's palette, full screen, seeded by the show (`scene_for(s, name="tunnel")`), with its vanishing point fading to black.
- **Year box:** black rounded rectangle, radius 8, y 30 to 88, width = year text width + 18, centered. Year in League Gothic 58 at center (80,59).
- **Date chip:** `MON D` in Inter Bold 13 accent, on a black rounded rectangle (radius 5) at y 96 to 114, centered.
- **Year count:** from the year on screen before (the playing show's year, or the current calendar year if nothing was playing) to the target over 20 frames with ease-out cubic (`travel_years()`), then holds.
- **20 fps.** At least 24 frames are shown even if audio starts sooner; the audio isn't delayed.
- **Sonos quality check:** covered by the travel screen. No extra UI.
- **Knobs during travel:** a date knob goes straight to S04 and the load continues; when audio starts, the Dial's now-playing footer appears. Stop cancels the load and returns to S04.
- **Out:** Landing (A3) when the player reports playback started.
- **Timeout:** 20 s with no audio, or an error, goes to S18.

### Landing: Travel to Playing (anim A3, `landing()`)

16 frames at 20 fps:

- **0 to 3:** the tunnel dissolves into the show's record art at full-screen size.
- **4 to 11:** the record shrinks into its corner (`zoomed_record`, k from 0.875 to 0), still turning.
- **12 to 15:** the Playing text fades in at 1/4 steps.

### S06 Playing (Ref `S06a` to `S06g`)

**Record:** the show's record art, center (136,34), r 50, visible in x 86 to 159, y 0 to 65. Spins at 33⅓ rpm while playing (A1).

**Top-left**

- Artist name, Inter Bold 11 accent at (5,1), on a black box that hides the record behind it.
- `MON D`, League Gothic 23, baseline y 34, x 4.
- Year, League Gothic 40, baseline y 64, x 4.

**Panel (from y 66)**

- Venue, Inter Medium 12 MUTE at (5,66), 1 line.
- Track title, Inter SemiBold 14 at (5,80), 2 lines with line height 15.

**Status row (y 110)**

- Icon at x 5.
- `n/N` in Inter Bold 11 at (17,110).
- Chips 6 px after the counter, in order: `SBD` (soundboard source), `FLAC` (lossless stream).
- Sonos room right-aligned at x 155 in MUTE, or an amber `OFFLINE` chip if the stream stalled more than 3 s.

**Progress:** y 125 to 127. Elapsed / duration of the current track. If duration is unknown, use `n/N` of the show.

**Track change:** title, counter and progress update in place. No animation on this screen.

**Seek (FFwd or Rew hold, Ref `S06e`)**

- The status row becomes an amber chip `+30s` or `−15s` plus `m:ss / m:ss` in Inter Bold 11.
- The progress bar thickens to y 123 to 127.
- Returns 1.5 s after release.

### S07 Paused / Stopped / Ended (Ref `S07a` to `S07c`)

- **Paused** (from the box or the Sonos app): the record stops where it is and the icon becomes amber pause bars. Nothing else changes. A pause from the Sonos app arrives within 2 s and looks identical.
- **Stopped:** the record stops and dims to 45%. Line 1 "Stopped", line 2 (Inter Medium 12 MUTE at y 95) "Press PLAY to start over". MUTE square icon. No progress bar.
- **Ended:** like Stopped, with "End of show" and "PLAY to hear it again".

### S08 Tapes (Ref `S08-tape-list`)

- **Reached by:** Select hold, or Menu > Tapes. Both open the same list for the dialled date.
- **Layout:** the Menu layout (three 37 px rows), title "TAPES", `n/total` right.
- **Rows:** in the archive's own best-first order (`resort_tape_date`). `tape_row()` splits the identifier:
  - Name (League Gothic 24): the source, from the tokens `sbd` SOUNDBOARD, `aud` AUDIENCE, `mtx`/`matrix` MATRIX, `fm` FM BROADCAST, else RECORDING.
  - Value (Inter Medium 11): the rest of the identifier after the date, without the source token. For `gd1977-05-08.sbd.hicks.4982.sbeok.shnf`: `hicks.4982.sbeok.shnf`.
- The tape now playing shows the accent dot. The list ends with BACK ("Keep the current tape").
- **Choose:** S05 with that tape.
- **Wording:** "tapes" everywhere (label row count, menu, list).

### S09 Random show (Ref `S09-travel-random`, anim A8)

- **Reached by:** Play hold, or Menu > Random show.
- Travel with the chip reading "RANDOM SHOW".
- The year box flickers random years within the band's range for 20 frames, eases to the chosen year over 12 frames, then the chip changes to `MON D`.
- Then the same as S05.

### S10 Menu (Ref `S10a` to `S10c`, anim A17)

- **Label row:** "MENU" MUTE left, `n/total` right.
- **Rows:** three visible, 37 px tall, starting at y 16, 53 and 90.
  - Name: League Gothic 24 uppercase, baseline y + 22, x 7.
  - Value under it: Inter Medium 11 at (8, y + 22).
  - Chevron: (W−15, y+12) (W−15, y+24) (W−9, y+18).

| Row | Value line | Choosing it |
| --- | --- | --- |
| ARTIST | Current band's screen name | Opens S11 |
| SPEAKER | Current output ("This box" or the room) | Opens S16 |
| RANDOM SHOW | "Surprise me" | Closes the menu, starts S09 |
| TAPES | "9 for May 8 1977". With one tape: "Only one for this date". With no show: "No show on this date". | Opens S08. Muted and skipped when there's one tape or none. |
| VISUALS | "Full-screen art: On" or "Off" | Toggles in place. Saved in the UI state file. |
| INFO | "Wi-Fi, IP address, version" | Opens S12 |
| RESTART | "Restart the Time Machine" | Opens S13 confirm |
| SHUT DOWN | "Turn off safely" | Opens S13 confirm |
| BACK | "Back to the music" | Closes the menu |

### S11 Artist menu (Ref `S11a`, `S11b`, `S11c`)

- **List rows:** four visible, 27 px tall, starting at y 16.
  - Mini record (radius 8) at (6, y+5), in the band's first scene and palette.
  - Name in League Gothic, auto-shrink, x 28, vertically centered at y + 13.
- **Order:** ALL BANDS (NEUTRAL swirl), then installed bands sorted by screen name as today, then BACK.
- **Opens** with the current band selected.
- **Choosing the current band:** closes the menu.
- **Choosing another:** S11c "Switching bands", then the program restarts into S02/S03.
  - The band name on two lines in League Gothic 30, in its accent, with a black box behind any line wider than 84 px.
  - The band's own record spins.
  - Status "Switching bands", sub "Back in a few seconds".
- No confirm step: switching is cheap to undo, and the press guard (R6) covers slips.

### S16 Speaker menu (Ref `S16a` to `S16d`, anim A6)

- **Rows:** THIS BOX, then Sonos rooms as discovered, then SEARCH AGAIN, then BACK.
- **Searching:** discovery starts when the menu opens. While it runs (up to about 10 s), a non-selectable row `LOOKING` with 1 to 3 animated dots (a step every 0.4 s) sits after the found rooms, and SEARCH AGAIN is hidden.
- **None found:** non-selectable "NO SONOS FOUND" row in MUTE.
- **Current output:** accent text plus dot.
- **Choosing a row:** switch output, show the S16d notice ("SPEAKER CHANGED" in accent, room name big, "The music plays there now.") for 2 s, then return to the screen the menu came from.
- **Switching fails:** notice "Couldn't switch" with "Still playing on [previous]".

### S17 Sonos room not found at startup (Ref `S17-sonos-missing`)

- Notice, 4 s: title "SONOS" amber, message "Can't find [room]", hint "Playing on this box instead."

### S18 Couldn't load a show (Ref `S18-fetch-failed`)

- Notice: "COULDN'T PLAY", "This show didn't load", "Press SELECT to try again."
- Select retries (S05). Any date knob goes to S04.

### S19 Wi-Fi dropped (Ref `S19-no-wifi`)

- Full notice only when nothing is playing and a fetch fails for lack of network: "NO WI-FI", "Lost the connection", "Trying again. Music resumes on its own."
- While playing, use the `OFFLINE` chip on S06 instead.

### Notices (template)

- Title Inter Bold 11 in amber (or the accent for confirming a choice) at (5,1).
- Message per the overflow rule, starting under the title.
- Hint Inter Medium 12 MUTE at (5,96), up to 2 lines.
- No buttons. Any control dismisses a notice early and is not otherwise acted on (R10).

### S12 Info (Ref `S12-info`)

- Four pairs at y = 16 + i × 27: label Inter Bold 11 MUTE uppercase, value Inter SemiBold 12 at y + 12.
- Pairs: Wi-Fi network name, IP address, Version (`gizzstream x.y (short SHA)`), MAC address.
- Never blocks. Stays until any control, or 60 s.

### S13 Restart / Shut down (Ref `S13a` to `S13d`, anim A9)

**Confirm screen**

- Question in League Gothic 40 (shrinks to fit), baseline y 50, x 5.
- Note in Inter Medium 12 MUTE at (5,56).
- Two rows, 25 px tall, at y 76 and 102: CANCEL, then the action.
- **CANCEL is selected by default.** Any knob moves, Select or a knob click confirms, Month or Stop cancels, 30 s cancels.

**Shutting down**

- Boot layout: "SEE YOU / SOON", status "Shutting down", sub "Unplug when it goes dark".
- The record slows to a stop over 2 s (A9), the backlight fades out, then the OS shutdown runs.

**Restarting:** "BE RIGHT / BACK", "Restarting", "Back in about a minute". The record keeps spinning until the process exits.

### S14 Screen sleep

- **Trigger:** 60 min with nothing playing (idle, paused, stopped or ended), or a Day hold.
- **Sleep:** the backlight fades to 0 over 0.6 s, then rendering stops.
- **Wake:** any control. The screen is redrawn first, then the backlight fades in over 0.3 s. The waking control does nothing else (R10).

### S20 Ambient: art fills the screen (Ref `S20a` to `S20c`, anims A13 to A15, GZ-D-020)

- **When:** on S06, playing, Visuals on, 45 s with no input. Never over menus, notices or the Dial.
- **Opening (A13, `opening()`), 22 frames at 20 fps:**
  - 0 to 3: the Playing text fades out.
  - 4 to 13: the record opens to fill the screen while coasting to a stop.
  - 14 to 21: it dissolves into the live scene.
- **The scene:** the show's home scene, the same one on its record, running full screen. At full size the record art lines up with the scene's first frame, so the hand-off is seamless.
- **Progress:** the 3 px bar at y 125 to 127 stays, on a black track.
- **Track change:**
  - The scene melts into the next one on the show's list over 1 s (20 frames, crossfade), seeded by the track number.
  - A caption fades in over 0.3 s, holds 6 s, and fades out: a black band whose top sits 16 px above the first title line and runs to y 124. `n/N` in accent Inter Bold 11 left and the date in MUTE right, then the title in Inter SemiBold 14 on 1 or 2 lines, the last ending at y 108.
- **Long tracks:** every 3 minutes without a track change, melt to the next scene (no caption).
- **Closing (A14, `closing()`), 12 frames:** dissolve to the record art (3), shrink to the corner (6), text fades in (3).
- **Any control** acts at once (R10) while the closing plays. A date knob goes straight to S04; Month goes straight to S10.
- **Pause, stop or end** from anywhere, including the Sonos app, closes to S06.
- **Guard:** if the engine averages under 12 fps for 5 s, ambient switches itself off for the session, stays on S06, and logs why.

---

## 6. The art engine (`gizz_viz.py`)

### How a scene draws

- A scene returns an 8-bit **index** image: which of 256 palette entries each pixel shows.
- Geometry (angles, distances, sine tables) is built once in `setup()`. A frame is a few whole-array integer adds and lookups.
- One lookup converts indexes to panel-ready RGB565 with ordered dithering: `Palette.lut565[bayer, index]`.
- `frame(t)` takes seconds, so motion speed never depends on the frame rate.
- Randomness comes from `Rand`, a small xorshift stream seeded from md5. The same show gets the same art on any machine and any numpy version.

### Scenes

| Name | Look | Palette style |
| --- | --- | --- |
| `swirl` | Tie-dye spiral, colors flowing outward along warped arms | smooth |
| `sunburst` | Poster rays that bend and breathe, in offset rings | flat bands, dark between |
| `plasma` | Lava lamp: slow, smooth color fields | smooth |
| `oil` | Liquid light show: flat blobs with soft edges | flat bands |
| `kaleido` | Plasma folded into 6, 8, 10 or 12 mirrored wedges | smooth |
| `nonagon` | Nine-fold kaleidoscope | smooth |
| `ripple` | Interference rings from three drifting centers | smooth |
| `tunnel` | Wormhole of spiral bands rushing toward you (also used for Travel) | smooth, center fades to black |
| `trails` | A glowing rose curve whose echoes drift outward and fade | black to band colors to white |

`review/scene-gallery.png` shows all nine in four bands' palettes. `review/record-gallery.png` shows eight bands across eight dates.

### Which scene a show gets

- `show_scenes(collection, date)` returns the band's list rotated to start at `seed(collection, m, d, y, "scene") mod len`. The first entry is the show's **home scene**.
- **Record art** = a 200x200 still of the home scene at t = 0, covering radius 1.3 (`texture()`). The record shows the disc of radius 1; blown up 1.6x it matches the full-screen scene.
- **Mini records** (menus, collecting) use the band's first scene with date (0,0,0).
- **Ambient** starts on the home scene and moves one step along the list per track change or per 3 minutes.

### Records (`record()` in `gizz_ui.py`)

- The art turns clockwise; the sheen (light) stays fixed.
- Dark label at radius < 0.165, a ring in the band accent from 0.165 to 0.20, a white spindle at < 0.035, all soft-edged.
- `zoomed_record(s, rot, k)` draws the record between its corner (k = 0) and filling the screen (k = 1): radius 50 to 80, center (136,34) to (79.5,63.5), both smoothstepped; lighting and label fade out as it opens; the disc edge grows to 1.3x the radius so it covers the corners.

### Adding a scene (for contributors)

```python
class Checker(Scene):
    """One line saying what it looks like."""
    name = "checker"
    def setup(self):                      # runs once; self.g is the pixel grid, self.rng is seeded
        g = self.g
        self.base = _u8((np.floor(g.x * 4) + np.floor(g.y * 4)) * 128)
        self.pal = Palette.bands(self.colors)
    def frame(self, t):                   # runs every frame; return a uint8 (h, w) array
        return self.base + np.uint8(int(t * 20) & 255)
```

Add it to `SCENES`, and to `GENERAL` or a band's list in `BAND_SCENES`. Rules for a scene: no per-pixel Python loops, no allocation of float arrays in `frame()`, and it must work for any `Geom` (full screen and the square texture).

---

## 7. Animations

All at 20 fps unless noted. `STEP` = 0.1745 rad, the record's turn per frame.

| ID | What | Trigger, end | Region (x,y,w,h) | Frames | Source |
| --- | --- | --- | --- | --- | --- |
| A1 | Record spin, 33⅓ rpm | Playing; stops on pause, stop, end | 84,0,76,66 | 36-frame loop | Cached per show, built during the first turn |
| A2 | Travel tunnel + year count | Select; ends when audio starts | full | ≥ 24, runs on | Live |
| A3 | Landing | Audio started | full | 16 | Live |
| A4 | Boot record | S01/S02, S13 | 84,0,76,66 | 36-frame loop | Cached once |
| A5 | Collecting mini record | Current band loading | 22x22 around the current mini record | 36-frame loop | Live |
| A6 | Speaker search dots | While discovery runs | the LOOKING row | 3 steps at 2.5 fps | Live |
| A8 | Random year flicker | Play hold or Menu | full | 20 flicker, 12 ease, then A2 | Live |
| A9 | Shutdown slowdown | Shut down confirmed | 84,0,76,66 | 40, speed × 0.92 per frame | Live |
| A10 | Backlight fade | Boot, sleep, wake, shutdown | backlight | 0.4 s in at boot, 0.6 s out, 0.3 s in | PWM |
| A11 | Screen crossfade | Any screen change not caused by a knob turn | full | 3 (0.15 s) | Live |
| A12 | Reel roll | Each Dial detent | the reel's box, y 17 to 52 | 3 | Live |
| A13 | Opening to ambient | 45 s idle on Playing | full | 22 | Live |
| A14 | Closing from ambient | Any control | full | 12 | Live |
| A15 | Scene melt | Track change, or 3 min | full | 20 | Live, two scenes blended |
| A16 | Hold bar | 0.25 s into a hold | 0,0,160,17 | fills to 0.7 s | Live |
| A17 | Menu scroll | Each detent | changed rows | 1 | Live |

- **A11 is skipped** for anything a knob turn causes. Knob feedback is always immediate.
- **A1/A4 cache:** each frame is the composed region including the artist label, panel-converted. 36 frames × 10 KB.

---

## 8. Rendering and timing rules (GZ-D-013, GZ-D-016)

1. **One renderer owns the screen.** Input and player threads post state; only the renderer draws and pushes. This replaces today's shared lock and direct draws.
2. **Idle means idle.** A static screen is drawn once and not redrawn. The renderer ticks only while something animates.
3. **Compose, then push the smallest rectangle** that changed: the spin box for A1/A4, a reel box for A12, the whole screen for scenes.
4. **Every pushed pixel is dithered** to exact RGB565 levels with a 4x4 ordered (Bayer) pattern anchored to screen coordinates, so full and partial pushes never disagree (`to_panel`, `rgb_to_panel`, `Palette.lut565`).
5. **Direct push.** Send pre-converted bytes with the driver's block write (`disp._block(x0, y0, x1, y1, data)` in the panel's own orientation) instead of `disp.image()`. `to_panel_bytes()` shows the conversion; `tools/pi_bench.py` uses this path and times it against the stock one. Keep `disp.image()` as the fallback.
6. **Time-based motion.** Animations read a monotonic clock. A late frame is skipped, never queued, so nothing slows down under load.
7. **Frame-rate tiers.** Target 20 fps. If the average draw + push time over 2 s exceeds 35 ms, drop to 15 fps; over 55 ms, to 10 fps. Log the tier.
8. **Knobs first.** Rendering runs off the input threads. A knob event retargets or cancels the current animation at once. No input waits on a frame.
9. **Tearing.** This panel has no sync signal over SPI, so it can't be removed, only hidden:
   - Push each frame in one transfer, as fast as the bus allows.
   - Favor slow, soft-edged, swirling motion (the scenes are built this way). Avoid fast full-height wipes and hard vertical edges in motion.
   - Dray saw the spin and the full-screen swirl on unit 1 and reported no tearing.
10. **Backlight (GZ-D-016).** Drive GPIO19 with `gpiozero.PWMLED` for the fades in A10, in 12 steps. Fall back to on/off if PWM isn't available.
11. **Odd panels.** Units with the `psychedelic_row` quirk have a 1 px offset and a 129x161 driver size. Draw the same 160x128 UI at that offset, as the current code does. Honor `upside_down` (rotation 270).
12. **Fonts** load once at start from `timemachine/fonts/`.
13. **Logging.** At debug level, log per-animation average draw ms, push ms and the tier.

---

## 9. Build notes for code that will be shared

Dray plans to share this with the Time Machine community. Proposals for the brief:

- **Layout.** Keep the new UI in its own package, for example `timemachine/ui/`: `theme.py` (palette, type, bands), `screens.py` (from `gizz_ui.py`), `viz.py` plus one file per scene (from `gizz_viz.py`), `render.py` (renderer and display push), `input.py` (section 3).
- **A classic switch.** Keep the old screen code behind an option (for example `ui: classic`) for at least one release. It gives a fallback for the gift unit and lets other owners opt in.
- **Settings**, in the existing options file or `~/.gizzstream/ui.json`:
  - `visuals` (on/off), `ambient_delay_s` (45), `fps_cap` (20), `seen_dial_hint`.
  - Per-band overrides: screen name, accent, palette, scene list. Adding a band should need no code.
- **Dependencies.** numpy is required (the Trixie setup already installs `python3-numpy`). Add it to the requirements files. Nothing else is new.
- **Tests.** The reference PNGs come from this machine's FreeType and float math. Compare with a small tolerance (mean absolute difference under 2/255 per channel), or regenerate the references on the build machine with `render_all.py` and review the diff once.
- **Licences.** The repo is GPL-3.0. League Gothic and Inter are SIL OFL 1.1; ship `assets/licenses/` with the fonts. All art is generated, and band names appear only as text.
- **A scene README.** Lift section 6's "Adding a scene" into the repo docs. It's the easiest way for others to contribute.

---

## 10. Proposed rulings

| ID | Ruling |
| --- | --- |
| GZ-D-006 | Visual system: black base, League Gothic display plus Inter text, one band accent, amber means "what you're turning / attention". |
| GZ-D-007 | Per-show generative record art from a scene library, deterministic from collection plus date; per-band palettes and scene lists; unknown bands get a name-derived color. |
| GZ-D-008 | Date format `MON D YYYY`, four-digit years everywhere. |
| GZ-D-009 | No marquee scrolling. Per-element truncate, wrap or auto-shrink rules. |
| GZ-D-010 | Fetching is the Travel animation (a tunnel, the year counting to the show's year), ending in Landing. |
| GZ-D-011 | Dial footer switches between year bars and now playing; 30 s idle returns to Playing and resets the dialled date. |
| GZ-D-012 | Menus: Month opens and backs out, any knob scrolls with hard stops, Select or a Day/Year knob click chooses, BACK row last, Stop or 30 s closes, music keeps playing, Cancel-default confirm for restart and shutdown. |
| GZ-D-013 | One renderer, dirty-rectangle pushes, ordered dither, direct byte push, time-based motion, frame-rate tiers; rendering never blocks input. |
| GZ-D-014 | Leftover upstream controls have no UI. |
| GZ-D-015 | Track title cleanup rules. |
| GZ-D-016 | Backlight fades via hardware PWM on GPIO19; backlight stays off until the first frame is drawn. |
| GZ-D-017 | Input model: instant acknowledgement, act on press or on release (never after a delay), one 0.7 s hold threshold, press guard, press ownership, optimistic screen, no restart of the playing show. |
| GZ-D-018 | Hold bar from 0.25 s; holds are shortcuts with a Menu path (Random show, Tapes). |
| GZ-D-019 | Dial date is three fixed reels that roll on each detent. |
| GZ-D-020 | Ambient mode: after 45 s idle on Playing the record opens into a full-screen scene; scenes melt on track changes; any control acts and brings the info back; Menu > Visuals turns it off. |

---

## 11. Open items for the design thread to confirm against the code

Facts I couldn't settle from here. Each has a fallback in the spec.

- **Pi timings.** Run `tools/pi_bench.py --screen` on unit 1 (and unit 2). If any scene can't hold 15 fps, drop it from the band lists rather than slowing everything.
- **Running show count** during collecting (S03 falls back to `k/n`).
- **Per-year counts** for the year bars. Derivable from `archive.tape_dates` keys.
- **Track duration** from mpv and Sonos for the progress bar (falls back to `n/N`).
- **SBD and FLAC** detection. `stream_only()` is what the current code uses for the soundboard dot.
- **Incremental Sonos discovery** for the LOOKING row. End-only discovery also works with this design.
- **Button events.** R2 needs press-down and release times per button. `gpiozero.Button` provides `when_pressed`, `when_released` and `active_time`.
- **The Power button** is a hardware shutdown with no screen involvement today. If it can signal the program first, show the S13 shutting-down screen.

---

## 12. Later ideas (not in this build)

- **Band-specific scenes.** For the Dead, mathematical rose curves are already in `trails`; a "roses" scene could go further. For King Gizzard, `nonagon` is the start; microtonal banding or a gator-scale texture could follow. Keep to original geometry, with no band logos or album art.
- **More classic visualizer motifs:** starfields, flow fields with particles, Lissajous scopes, fractal zooms.
- **Odometer digits:** rolling each digit of the year rather than the whole reel.
- **A scene picker** in the Menu, for owners who want one scene always.
