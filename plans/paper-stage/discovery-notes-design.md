# paper-stage discovery: the written design

Sources: `/Users/drayensor/dev/gizzstream/plans/paper-engine/design/SPEC-OVERHAUL.md` ("SPEC Lnnn"), `design/COSTS.md`, `KEEP-CHANGE-DROP.md`, `BUILD-ORDER.md`, `README.md`, `design/tools/hands.py` in the same folder, `/Users/drayensor/dev/gizzstream/plans/paper-stage/BRIEF.md` ("BRIEF Lnnn"), `/Users/drayensor/dev/gizzstream/timemachine/ui/states.py` and `ui/papermoon/`. Nothing was run.

## Brief claims checked

| Claim | Verdict |
| --- | --- |
| Design package is in the repo since build 1 (L76) | holds. "never edited" was not checked (needs git) |
| SPEC sections 2 to 5.3, 5.7, 6 (OV-38, OV-39), 7, 8, 9 and COSTS.md exist (L76-77) | holds |
| `tools/hands.py` has `Dial`, `Travel`, `Playing`, `Art` (L77-79) | holds, at `plans/paper-engine/design/tools/hands.py`. It is not in the repo's `tools/papermoon/` |
| Drawing code is `timemachine/ui/papermoon/`, pictures `test/reference/papermoon/` (L79) | holds |
| Ruling 5: table in OV-28; `motion.sign/lamp/notice/page` | holds (SPEC L203-210, L473) |
| Ruling 7: postmark 2.0 s, OV-34, `SAVED_HINTS` texts | holds (SPEC L277-279, L529; `states.py` L82-85) |
| Ruling 9: fills in "the same 0.45 s" | holds (SPEC L403: held 0.25 s, strip 0.45 s, acts at 0.7 s) |
| `trip.hold` paints 24 rows (L96) | holds in code (SPEC L403 says y 0-23; OV-29 text L212 says y 1-16) |
| Ruling 10 follows the OV-48 table | holds for the four rows named (SPEC L435-438). OV-48 has a fifth row, menus, not in this build |
| `adapter.view` never fills `View.saved`, takes `kind` as argument (L95) | holds |
| `adapter.Posted` docstring says `turn` for every post (L97) | holds |
| "Favorite added" is a `Static` notice for `SAVED_SECONDS` 2.0 (L118) | holds (`states.py` L1229-1238) |
| GZ-D-047 to 051 taken (L169) | holds (`docs/UI.md` L1101-1112) |

## 1. Numbered rules

Status: **B1** = done by build 1 (in the drawing or sending code; nothing to write); **NOW** = this build writes behaviour for it; **WIRE** = drawn by B1, this build must feed or trigger it; **LATER**.

| OV | SPEC | Testable statement | Status |
| --- | --- | --- | --- |
| 1 | L29 | Cut paper, light from upper left, 1 px lit edge, shadows not black | B1 |
| 2 | L33 | Moon at (121,38), r 29, on Dial, Playing, Volume | B1 (Volume LATER) |
| 3 | L36 | Light says how things are (section 2) | NOW |
| 4 | L39 | Nothing jumps: band line, date, moon keep their places; Dial, flight, Playing are one picture | WIRE |
| 5 | L41 | Ink 255,243,222; amber 255,190,40 only for where you are and what you turn, press, use; also stars | B1 |
| 6 | L45 | No scrolling text; smaller, 2-3 lines, or pages | B1 |
| 7 | L48 | Contrast at least 4.5:1 | B1 |
| 8 | L52 | Sentence case; capitals only as printed on the box; no chips or SBD/MTX/FLAC abbreviations | B1; applies to any text `paper.py` passes |
| 9 | L55 | Nothing unknown is claimed (section 2) | WIRE |
| 10 | L59 | Same show, same picture; only the flight is told the year; The drive reads the show list | B1 (Drive LATER) |
| 11 | L66 | Gel: 7 colors, 256-step OKLab ramp, last three dark | B1 |
| 12 | L69 | Gel per decade; Dead four; others turn 9 deg per decade, max 27 | B1 |
| 13 | L73 | Unknown band: pool of 12, turned up to 12 deg; 8 deg per decade, max 30 | B1 |
| 14 | L77 | Record papers: 6 plus lamp, 2-4 sets | B1 |
| 15 | L80 | KGLW album eras (8) | B1 |
| 16 | L83 | `palette`/`eras` give 4 colors; new `gel` 7; `accent` unused | B1 |
| 17 | L97 | Type by cap height, 8x supersample (4x from 22 px) | B1 |
| 18 | L100 | Prepared fonts | B1 |
| 19 | L104 | Missing letters swapped or left out | B1 |
| 20 | L106 | Yellow goes brown, not olive, in the dark | B1 |
| 21 | L125 | Town from the venue line (10 buildings, 14 landscapes) | B1 |
| 22 | L131 | Weather by month and place; 34 flakes or 13 | B1 draws; NOW stills it on pause |
| 23 | L141 | Dial layout, table L144-159 (below) | WIRE/NOW |
| 24 | L173 | One flight, any length, at least 1.2 s, nothing repeats visibly; no separate landing request (brief keeps it) | NOW |
| 25 | L181 | RandomTrip's 20 years are dropped | NOW (ignore them) |
| 26 | L194 | Sign turns: hall, rest of venue, town, kind, room, "Lossless FLAC", "Saved on this box"; 2.8 s each; only what is known | WIRE (kind, saved are new) |
| 27 | L197 | Song one line at 13.5 px or more, then 2, then 3; longer pages every 5 s | B1 + NOW (clock) |
| 28 | L200 | Strip is the whole show; the playing slot 30 px; past 40 songs one line with a mark; state table | NOW |
| 29 | L212 | Hold strip, amber fills left to right, "HOLD: ..." texts, BOLD 8/7.6/7.2 | NOW |
| 34 | L277 | Postmark (section 2) | NOW on Playing and Dial; list moon and Tie-dye heart LATER |
| 38 | L352 | Art opens from the moon (section 2) | NOW, except "new song opens next scene" (ruling 8) |
| 39 | L357 | Song name rises on a new song, 6 s in all, sinks; Playing's place and size, with strip | NOW |
| 42 | L370 | Moves are functions of time; a late picture is left out; at 20 pps same length | NOW |
| 43 | L373 | A control answers in the next picture; measured 54 ms median, 83 p95, 107 worst | NOW (README L93-94: build 2 measures again) |
| 44 | L377 | Art goes through the record; hand-opened screens at once; other changes keep the short crossfade | NOW (ruling 11) |
| 45 | L420 | 30 whole pictures a second | B1 |
| 46 | L423 | One draw thread, one send thread, one slot | B1 |
| 47 | L428 | Steps 30/20/15/10 | B1; its `fps_cap` half replaced by `paper_fps` (GZ-D-050) |
| 48 | L430 | Made ahead (section 3) | NOW; menu row LATER |
| 49 | L445 | Switch interval 0.0005, `gc.collect` + `freeze` | B1, corrected by GZ-D-051 |
| 50 | L450 | Caches bounded: 32 per show, 48 per gel, 240 per face, 72 fonts/date pieces, 8 gels | B1; brief wants a test over 500 shows |
| 51 | L452 | A progress update never makes a new stage | NOW |

Out of scope: OV-30/31/32 (lists), OV-33 (messages), OV-35 (16 scenes; only rose now), OV-36 (scene contract, L307: `draw(t)` 128x160x3 float32, deterministic, at most 25 ms; rose done in B1), OV-37 (scene choice, build 4), OV-40/41 (art packs, names), OV-52 to 54.

### Dial facts under OV-23 (L144-169)

Band line (6,12.5) BOLD 8, x 17.5 with heart; heart (9.5,8.8) r 5.2; month/day (5,38.5) CUT 21.5; year (5,69.5) CUT 27; bulbs x = 4.5 + 5.03(n-1), y about 76; year hills stand on y 104, height 2 + 11.5 (shows/max)^0.72; bus 15 px; venue (5,113), town (5,125); "9 tapes" from two up, "2 bands" instead, right edge 155.
- No show: lamp off; "No show this date" / "Press DAY for the next", or "No shows in 2001" / "Turn YEAR for more".
- SELECT where nothing plays: lamp tries twice (replaces the blinking date).
- First time: "Turn MONTH, DAY and YEAR" / "Press SELECT to play" (`seen_dial_hint`).
- Today in history: band line says so for 3 s.
- While another show plays: line 1 the dialed hall and town; line 2 a small moon at (10,121.4) r 5.2 and "May 8 1977  Dark Star" at x 19.
- Several bands loaded: band line "All bands"; `combined` keeps the hills still.
- L540-541: no hall = town alone; neither = "Somewhere on the road" / "The tape doesn't say where", or "Venue not known".

## 2. OV-28, OV-3, OV-9, OV-34, OV-51 and the moves

### OV-28: states of Playing (L200-210)

"The strip is the whole show. One slot for each song, the one that plays is 30 px long and fills up. Past 40 songs it is one line with a mark. This replaces the "12 of 22" text and the progress bar."

| State | Lamp | Sign | Song line | Strip | Still or moving (move table) |
| --- | --- | --- | --- | --- | --- |
| Playing | on | its turns | the song | fills | Record 16 s a turn; weather; first sign turn at 3.5 s, then every 2.8 s (0.30 s move); song page every 5 s |
| Seeking | on | "+30 sec" or "-15 sec" | "12:41 of 18:02" | follows | Sign moves 0.20 s; stays 1.2 s after the last step |
| Offline | on | "Offline. Waiting." | the song | stands | Text gives no still rule |
| Paused | 38% | "Paused" | the song | stands | All still. Lamp down 0.30 s, sign 0.20 s, then "Still: draw nothing more" |
| Stopped | off | "Stopped" | "PLAY starts over" | empty | Same move to 0, then still |
| End of the show | off | "The end" | "PLAY to hear it again" | full | As Stopped |

Code notes: `night.View.offline` exists but `playing`/`night` do not read it, so "Offline. Waiting." must be passed as the notice. Weather is drawn whenever lamp > 0, so a paused picture still has weather and needs a frozen `t`. `hands.py` draws stopped with n=1, frac 0 and ended with n=N, frac 1; it has no offline state and no "12:41 of 18:02" line.

### OV-3 (L36-38)

"Light says how things are. Playing: the lamp is on. Paused: 38%. Stopped, ended, or no show on this date: off. Volume: as bright as the music is loud. Something went wrong: the moon has come off its string and lies on the ground. Shutting down: the moon sets." This build: the first three; the others are LATER.

### OV-9 (L55-58)

Nothing is claimed that isn't known. A show without a venue gets a road sign "On the road". No weather for a place we don't know; weather comes from month and place; a recorded night gets its real weather (`places.REAL`, only May 8 1977, snow).

### OV-34 (L277-279)

A kept show gets its own postmark from town, band and date. On Playing and the Dial it lands on the date, waits, flies to the band line and is a heart from then on, 2.0 s. The sign, or the Dial's two lines, say "Favorite added" and how the copy goes. Timing (L404): lands 0.10 s, stays to 1.25, flies to 1.62, heart glows 0.28; 60 pictures. Texts (L529): "Copying it to this box." / "Copying an audience tape for offline." / "Copying another tape for offline." / "This one streams only." Failure: "Couldn't add it" (L530).

### OV-51 (L452-454)

"A progress update must never make a new stage. `adapter.stage(view, now)` keeps the one that is on when only song, place in the show or progress changed." A new one costs about 70 ms (a guess). `adapter.same_stage` compares code, band, date, venue, kind, room, flac, saved, part; not offline, tapes, bands or heart.

### Move lengths used by this build (L385-416)

Reel 0.25 s (month/day y 15-41, year y 40-72). Venue words (y 103-127) gone at once, back between 0.20 and 0.40 s. Moon turns after the knob is still 0.2 s, over 0.40 s; a fast spin turns it once. Sky 0.40 s. Bus 0.45 s. Dial lamp 0.30 s. Lamp tries 0.45 s, twice to 60%. Long hall pages 3.2 s after the click, then every 2.8 s. Take-off: street falls 0.45 s, full speed after 0.55. Flight 7 sheets a second, at least 1.2 s. Landing 2.05 s: sheets slow 1.5 s, moon grows 1.3 s, town 0.4-1.4 s, windows 1.3-1.6 s, song and strip 1.25-1.8 s. Art opens 0.80 s, closes 0.45 s. Song name up 0.25 s, down 0.25 s, 6 s in all, from y 81-95 down.

## 3. OV-48 and costs

"All of it runs on `ui-prebuild`" (L430-443):

| What | Asked for | Used | This build |
| --- | --- | --- | --- |
| Stage, first picture, rising pieces (`Trip.prepare`) | 0.45 s into the flight | At landing; the landing waits | yes |
| One Dial picture at this show (hills and bulbs in its colors) | 1.2 s after Playing starts | When a knob turns | yes |
| Next scene and its first picture | Right after that; 1.8 s after a scene began to open | When art opens or changes; until ready the present picture stays | first half only (one scene) |
| Postmark | When YEAR held 0.25 s | When the hold fires | yes |
| This day, Favorites, Settings | 0.3 s after menu opens | One click later | no (build 3) |

`Trip.prepare` rests 5 ms between steps. In `hands.py` the first picture is `draw(6.0)`.

COSTS.md, Pi (unit 1, app stopped), ms, median / slowest in 20:

| Step | ms | Note |
| --- | --- | --- |
| Dial after a Day click / Year click | 18.7/23.2, 24.7/43.3 | |
| Dial standing / Day turning / bus driving | 10.1/10.3, 11.4/39.0, 15.8/16.1 | |
| Take-off / on the way / landing | 29.5/37.8, 20.1/23.0, 22.8/41.8 | older code, upper limits (guessed now about 23, 17, 18) |
| Playing / sign turning | 8.6/8.9, 12.3/29.1 | |
| Lamp going down / holding a button | about 23 / about 11 | guesses |
| Keeping a show | 9.7/35.1 | |
| Record opening | 9.6/26.0 | |
| Song's name over art | about 4 | guess |
| Art rose | 19.5/32.3 | older code (guess about 12) |
| Sending one picture | 10.6-11.6, 24 worst | 15-17 inside the app |

A guess is the stand-in times 10, stated as possibly off by a third. Hands-on run: 29.8 pps over 197 s, draw 11.2 median, 29.7 p95, 94 worst.

Made ahead (COSTS L74-80): stage + first picture about 70 ms, 2.4 MB (+1.2 MB after a minute); with landing pieces about 180 ms, 9 MB; postmark about 220 ms, 30 KB; Dial in new colors about 40 ms, 2 MB; rose made ahead about 20 ms (guess), 0.8 MB. At most two scenes held.

**Mac figures: not found.** COSTS.md has none, and I saw none for the paper look elsewhere in what I read. For ruling 12 or fork L52 they must be measured (`tools/papermoon/bench.py`; the orchestrator would have to run it).

## 4. Where the text differs from the brief (brief wins in all rows)

| # | Package text | Brief |
| --- | --- | --- |
| R3 | SPEC L471: "Each post with another date is one `turn`"; silent on same date. `adapter.Posted` docstring: turn for every post | Same date must not call `turn`; venue posted at once; SELECT on nothing = one `blink()` |
| R4 | SPEC L175-177, L472: "no separate landing request"; KEEP L80 "They are one request now" | `Travel`, `RandomTrip`, `Landing` stay as requests; one `Trip` serves them |
| R8 | OV-38 L353: "A new song opens the next scene"; move table L413: next scene on a new song or 3 min; OV-48 L437 "1.8 s after a scene began to open" | One scene (rose); a new song keeps it and shows the name; no `art-next` |
| R9 | OV-29 L212: hold strip on any screen | `trip.hold` over paper pictures only; today's bar over today's menus |
| R10/R12 vs fork | OV-48: "Until it is ready the present picture stays"; landing "waits for it" | Fork L53: "Draw what is ready... a control never waits"; ruling 4: if prepare fails, land with live pieces |
| R12 | BUILD-ORDER (build 2) and README L89-91: turn down `fps_cap` to 20; OV-47: `fps_cap` 1..30 | `paper_fps` 20 is the way out (GZ-D-050) |
| R10 | OV-48 fifth row (menus) | Not in this build |
| R7 | OV-34 covers success; L530 puts failure on the "sign" | Failure also in the Dial's two lines; screen already left = today's notice rule |
| Fork L55 | `hands.py`: knob or STOP in flight abandons the trip; SELECT/DAY/YEAR over art only close; art opens after 12 s; no band pick on SELECT | `states.py` decides: load goes on after a knob turn; a press over art closes and acts; `ambient_delay_s` (45); two bands open the band list |
| R1 | OV-39 6 s; seek notice 1.2 s (L402). Today's `CAPTION_SHOWN` 7.0 (`states.py` L46), `CHIP_SHOWN` 1.5 (L34) | "same... timers" (ruling 1) against ruling 8 and fork L54. **Open**, see O1 |

Rulings 2, 5, 6, 11, 13: no conflicting text found. Ruling 2 (names stay) and ruling 13 are not addressed by the package.

## 5. Left open for this build

"Default" is what the fork table gives. L61: "The choice that leaves today's look and the controls as they are. Note it in AMENDMENTS.md." L55: today's rules in `states.py`. Where the table gives only a direction, the reading of it is mine.

| # | Gap, with the text | Default |
| --- | --- | --- |
| O1 | Timers vs drawing. "stays 6 s in all" (L357), "stays 1.2 s after the last step" (L402); the controller holds 7.0 and 1.5 | L55/L61: leave the controller; the run decides only what it draws. Reading: draw 6 s and 1.2 s (L54). Put on the card |
| O2 | Seeking line "12:41 of 18:02" (L206). The request passes `seek=(total,pos,dur)`: the total accumulates (+60, not only +30/-15), and `dur` can be `None`. `hands.py` does not show it | L55: show the controller's numbers. Unknown duration: nothing named; reading: keep the song |
| O3 | Seeking while paused is allowed by the controller; the table gives "Paused" (L208) or the seek (L206), not both | L55: today shows the seek |
| O4 | Offline: no rule for offline + paused, or offline on Dial or art; no still/moving rule. 3 s stall (`states.py` L33) | L61; reading: paused wins, as `states` judges offline only while playing |
| O5 | "one slot for each song": skip burst changes track at once, jump sent 0.6 s later. No rule | L55: draw the posted track; no new stage (OV-51) |
| O6 | Quiet load (tour while not on Playing): `play_state` stays "ended" and no `Spin` is posted while loading. No text | L55/L61: unchanged; "The end" stays until the next post |
| O7 | Tour next show from Playing/art: "SELECT lets the street fall away" (L173) assumes a Dial | Ruling 4: no street. Art closes first, then `Travel` |
| O8 | Two or more bands on a date: SELECT goes to today's band list, so the flight has no Dial on screen | Ruling 4: no street |
| O9 | "A random show says "Random show"... a favorite "Random favorite"" (L180). Random favorite arrives as `RandomTrip` (`states.py` L1742 -> L840), the same as random show; the request has no favorite flag. A picked favorite is a plain `Travel` | L61 would give "Random show", which contradicts L180. Needs a decision or a flag added in the controller |
| O10 | "0.45 s into the flight" (L435): the flight's `ShowView` has no track, count, kind, saved, room or FLAC; only `Landing` brings them. If they differ, `same_stage` is false and a second stage is built at landing (70-180 ms). This is my inference from code; not run | Fork L53: draw what is ready. The architect must settle what `prepare` is given |
| O11 | "The flight lasts for as long as the show needs to load" (L174), but `states.py` L32/L626-628 ends Travel after `NO_AUDIO` = 20 s with today's "Couldn't play". BRIEF L207 asks for a 60 s load test | L55: the 20 s rule stays; a 60 s case ends at 20 s |
| O12 | Knob turned in flight: `states` returns to Dial and the load goes on; `on_playing` then posts `Dial`, no `Landing`. No text | L55 |
| O13 | "after "No Wi-Fi"": the Wi-Fi notice is today's screen; a `Landing` may follow with no flight | Ruling 4: a trip that lands at shortest length, no street |
| O14 | Sonos: "the room it plays in" is a sign turn (L196). Pause made in the Sonos app; position unknown in the skip window | L55: draw what is posted; unknown = sign says less (OV-9) |
| O15 | All bands: "combined gives years... "All bands"" (L169). The posted `ShowView.collection` is one real band; `combined` is set | Ruling 3 feeds counts. The band line needs "All bands" passed in (inference; check `adapter.Posted`) |
| O16 | Favorite over `Static` notice: the controller is in state `notice`, where any control closes it; OV-34 draws it on Playing/Dial | Ruling 1 keeps the state; the paper run needs the screen underneath. Ruling 7 for a left screen |
| O17 | "Couldn't add it" has a text but no length or motion | L61: today's 2.0 s |
| O18 | Ruling 10 "the postmark while Year is held": YEAR also holds "Remove show" | L61; reading: prepare only for "Save show" |
| O19 | Dial picture "1.2 s after Playing starts": `hands.py` asks only when art is on | Ruling 10 is unconditional: ask with visuals off too |
| O20 | Dial posts with `hot=None` (Today in history, redraws); "one `turn(date, hot)`". No roll rule | L55; follow `motion.Dialer` |
| O21 | "Today in history" for 3 s: today's `top_left` is "TODAY IN HISTORY"; OV-8 wants sentence case | Pass the flag; the drawing supplies the text |
| O22 | Slow-scene guard: ruling 8 keeps it; SPEC is silent | L55: art off until restart, Playing stays |
| O23 | A scene not ready when art is due (OV-38 "made ahead") | Fork L53, OV-48: keep the present picture, or draw what is ready. Controls never wait |
| O24 | Scene step every 180 s (`AMBIENT_STEP`) and on a new track; only rose exists | Ruling 8: same scene; a new song shows the name; a timed step changes nothing |

## Traps

1. A second `turn` on the same date restarts the moon's wait and the venue's words (`Dialer.turn` always sets `at`).
2. `Dialer` counts in twentieths. The run passes `step * 20 / 30` and counts skipped pictures (SPEC L486-496). `Trip` `i` is also twentieths since SELECT.
3. A paused picture keeps weather (lamp 0.38 > 0): freeze `t`, then stop sending.
4. `View.offline` changes nothing in the picture; pass the notice. `adapter.view` never sets `saved`; `kind` falls back to `sbd`/`mtx` when empty.
5. `trip.hold` covers 24 rows and draws on the picture given: pass a copy, and restore all of them on let-go.
6. `hands.py` is a stand-in: follow it for when moves start, not for what controls do.
7. The controller's art path still asks `warm_for`/`pre_for` for today's scene frames; ruling 8 says the old scenes are not drawn in the paper look (inference: check the prebuild area).
8. COSTS numbers were taken with the app stopped; flight and rose rows are from older code.

**Confidence:** high for the rule text, move lengths and COSTS figures (read directly). Medium for O10, O15 and trap 7, which are inferences from code and need the renderer, controller or prebuild discoverers' findings.
