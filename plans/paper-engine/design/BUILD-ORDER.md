# Build order

Six builds. After each one both boxes work in full, and each can be undone with one line.

**The biggest visible change is build 2**: the Dial, the flight and Playing. It comes right after the engine, which
has to come first and shows nothing.

## The switch that makes this safe

Every update reaches both boxes. Without a switch, the owner of the gift would live for weeks with half of one look
and half of another. So `ui.json` gets one new key:

```json
{ "look": "paper" }
```

Without the key, or with anything else, a box shows today's look and none of the new code runs. Dray sets it on unit 1
from build 2 on. Unit 2 changes once, in build 5, when everything is finished. Going back is taking the line out and
restarting.

## Build 1. The engine

Nothing changes on the screen.

- `papermoon/` becomes `timemachine/ui/papermoon/`, the six fonts go to `timemachine/fonts/` with their licenses, and
  `setup.py` lists them. `core.FONTS` is the one line that says where the fonts are.
- The reference pictures become a test: `tools/render.py --compare` has your limits. `reference/screens` (111
  pictures, 2.2 MB) belongs in the repo. The strips (12 MB) are for looking at; keep the few you want to test.
- The renderer sends on a thread of its own, takes RGB565 as well as Pillow pictures, and can run at 30 a second
  (OV-45 to OV-47). Today's requests keep their own rate of 20.
- `settings.py` reads `look`, `fps_cap` up to 30, and `gel` in `bands`.

Check on unit 1: today's look runs as before, `stats()` shows no more late pictures than now, and `bash play.sh bench
--soak 20` from this package shows how warm the box gets at 30 a second.

Can go wrong: the sending thread. It is the one part of the new engine that today's look depends on at once.

## Build 2. The Dial, the flight, Playing, and one scene

**The biggest visible change, and the everyday path of the box: choose a date, travel, hear the show.**

- `Dial`, `Travel`, `RandomTrip`, `Landing`, `Spin` and the hold strip in the new look, with all states of Playing:
  paused, stopped, the end, seeking, offline, a favorite with its heart and its postmark.
- One full-screen scene, the rose, with opening, closing and the song's name. So the whole circle is there: Dial,
  flight, Playing, art, and back.
- The stage, the postmark and the next scene are made ahead (OV-48).
- Menus and messages still look like today. Only on unit 1, because of the switch.

Check on unit 1: **with music playing from archive.org, on the headphone jack and then in a Sonos room.** That is the
first time the design draws beside the sound. Ten minutes of dialing and an hour of art. Late pictures, skipped sound,
temperature, memory. If something is short, the first thing to turn down is `fps_cap` to 20.

## Build 3. Every list and every message

- The one list for menu, settings, artists, this day, bands of a date, tapes, speakers, favorites and all questions.
  The menu in its new order (OV-32).
- Messages, starting up, collecting, changing band, updating, volume, info, Wi-Fi setup, shutting down.
- Notices move now, so they are runs with a time instead of one still picture.

After this build no old screen is left with the switch on, except `Screen trouble`, which stays plain on purpose.

Check on unit 1: scan the Wi-Fi code with a phone. Start the box with the network unplugged. Let an update run.

## Build 4. The other fifteen scenes

- All scenes, which one comes when, cues, the deep lists.
- `scenes` and `cues` in `ui.json` with old and new names, `art: false`, the owner's art packs in Band art and the
  bouncing icon.
- `tools/art_pack.py sheet` draws Band art and the icon in place of the old scenes with stencil and parade. `add`,
  `check` and `push` stay as they are.

Check on unit 1: Dray's own packs in `~/.gizzstream/art/`. An evening of art.

## Build 5. Paper for both boxes

- `look` is `paper` when the key is missing. `"look": "now"` still gives the old one.
- `docs/UI.md` describes the new look. The phone page takes its colors from it.

Check on unit 2 before its owner does, or right after: 1 GB of memory, the same tests as in build 2.

Wait at least two weeks before build 6.

## Build 6. Clean up

- Out: `scenes.py`, `records.py`, `overlay.py`, the pre-built frames in `prebuild.py`, the drawing in `screens.py`
  except the plain fallback, the old requests, League Gothic, Inter, the old reference pictures, `ERAS`, accents and
  palettes in `theme.py` that nothing asks for any more, and `look` itself.
- `tools/bench.py` takes the place of `tools/pi_bench.py`.

## If something has to wait

Build 4 can come in parts, any number of scenes at a time: the show's list simply leaves out what is not there yet.
Build 3 should not be split: half a menu in paper looks like a mistake. Builds 5 and 6 can wait as long as you like.
