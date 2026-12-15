# Card items: ui-app

Behaviour the owner will notice that the brief and memo do not spell out. Each is decided; the reason follows. Only the last item is a route-back, with its default.

- 60 min idle sleep sets the jack audio device to `"null"`; a Day-hold sleep leaves audio alone (D-13). Why: classic does exactly this.
- A pause, stop or show end during Ambient plays Closing, then the paused Spin 0.6 s later (D-14). Why: a Spin posted at once would cut Closing short.
- FFwd/Rew taps are sent as one jump 250 ms after the last tap, or as soon as a busy player frees (D-30). Why: brief ruling 7's test (five taps give one `jump_to(+5)`).
- Rew on track 1, and taps that add up to no move, restart the current track from 0:00 on both players (D-43). FFwd on the last track, including a burst of taps that stops at the last track, does nothing: no player call and no screen change (M7, D-55). Why: SPEC "Rew on track 1 restarts it"; for the last track the owner chose "Do nothing", as classic does.
- OFFLINE shows when playing and the position has not moved for over 3 s, never while a player call is in flight (D-6, D-48). Why: the stall the brief names, without a false alarm during GD's 5 s seek.
- A second control's hold while a hold bar is up is ignored (D-31). Why: there is one bar.
- On "Couldn't play" (S18) only Select and the date knobs act; on "No Wi-Fi" (S19) any control closes it (D-38). Why: memo 6a.
- FFwd/Rew held during Ambient skip once and do not seek (spec B2). Why: hold labels exist only on S04, S06 and S07 (D-11), so every other control acts at once; already a route-back on the card as B2.
- `TODAY IN HISTORY` shows 3 s after a Year press; a second press on that date goes to the next year with a show (R3). Why: brief ruling 5 names the label and `docs/CONTEXT.md:36` the second-press rule (classic `year_button`, `livemusic.py:577`); 3 s is our pick, inside the notice range of memo 6a.
- The 60 s Wi-Fi texts "Still looking for Wi-Fi" / "Check that the router is on" and the Month notice text (R10). Why: the brief gives "Still looking for Wi-Fi" and the Month text; "Check that the router is on" comes from `plans/ui-engine/design/SPEC.md:275`.
- Brightness 0.65 applies to `tools/ui_demo.py` as well as the app (D-19, D-41). Why: brief ruling 4, "so the demo tool matches".
- Classic startup now writes `"UI": "classic"` into the options file, because `main.py:61` saves every default key. Why: brief ruling 1 adds the key to `default_options()`; `config.load_options` reads only keys that have a default.
- The Sonos skip window also applies to classic next/prev; after a reversal (next, next, prev) a lagging report of an earlier slot is ignored (D-45). Why: brief ruling 8 ("Classic next/prev get this too") and memo 3a.
- Shows added by the 5-hourly archive update reach the Dial once the update ends (D-47). Why: classic shows them too.
- While that archive update runs, Select, Stop and skips wait for it to end. The screen and knobs stay responsive, but a Select can reach "Couldn't play" after 20 s (D-47, review round 2 minor 3). Why: the update and the player share `archive_lock`, as classic's update shares the event-loop lock.
- Only the art-only frames of Landing, Opening and Closing are pre-built; their text and blend frames stay live. This is narrower than brief ruling 10, which names Closing's text frames and a whole Landing. H5's 19 fps goal is unchanged (D-42, review round 2 minor 5). Why: those frames depend on the track, progress and chips, so a pre-built copy would miss on most shows. Route-back: the default is as written; the owner may ask for ruling 10's wider set.
