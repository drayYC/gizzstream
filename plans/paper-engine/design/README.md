# Paper Moon: the package

The third round of the gizzstream graphics overhaul. From Vesper, for Dray and for the gizzstream thread. 2026-12-23.

Dray picked this direction in round 1. In round 2 he played it on the box's own screen: he kept all 16 full-screen
scenes, and wrote "all pass" for the whole design under the real knobs and buttons. This is that design as something
to build from.

## What is in here

| The brief asked for | Here |
| --- | --- |
| 1. Exact positions, sizes, colors, overflow rules, every animation | `SPEC-OVERHAUL.md`, rulings OV-1 to OV-54 |
| 2. Code that draws every screen and scene | `papermoon/`, numpy and Pillow only |
| 3. Pictures of every state, strips of every animation | `reference/screens/` (111), `reference/anim/` (56) |
| 4. What each effect costs, and a bench | `COSTS.md`, `tools/bench.py` |
| 5. The order to build it in, biggest visible change first | `BUILD-ORDER.md` |
| 6. Keep, change, drop | `KEEP-CHANGE-DROP.md` |

`overview/` has five sheets to look at first. `fonts/` has the six font files with their licenses.

**Start with** the sheets, then sections 1 to 5 of the spec, then the build order.

## See it move

On the box, silent, saves nothing, and starts the app again when you quit:

```text
bash play.sh                      the whole design under the box's own knobs. q in the terminal ends it
bash play.sh bench                how fast this box draws it, about two minutes
bash play.sh bench --soak 20      the same, then 20 minutes of full-screen art with the box's temperature
bash play.sh check                every show on this box through the design. The music can keep playing
```

On a computer (`pip install numpy pillow`, and Pillow with `raqm`, as for your own pictures):

```text
python3 tools/render.py --compare          draws all reference pictures again and compares them
python3 tools/render.py --sheet sheets     enlarged sheets of everything
python3 tools/check.py states              looks at every state for cut words, words that touch, and low contrast
python3 tools/check.py bands               the same for shows of every band
python3 tools/check.py shows               the same for 3,073 real shows
python3 tools/soak.py scenes 60            scenes at random moments; looks for crashes and pictures that differ
```

Two scenes also have reference pictures with the art packs that come with the app. For those, put the app's folder in
`PYTHONPATH`; without it, `--compare` leaves them out.

## What has been checked

On a stand-in (Python 3.13 with the box's numpy and Pillow, no panel), with exactly this code:

- 161 states and band names, 2,379 made-up shows over the whole life of all 26 bands, 7,158 real shows: no word cut,
  nothing off the edge, no two lines touching, no contrast under 4.5.
- 197,760 pictures of the 16 scenes at random moments, for all bands, and 1,632 more over King Gizzard's eras: no
  crash, and the same picture twice.
- 179,542 pictures of random knobs and buttons, nearly three hours of use: no crash.
- All reference pictures drawn again: none differ.

On Dray's box, with the code of that afternoon: his keep on all 16 scenes, "all pass" under the real knobs, and the
timings in `COSTS.md`. His box knows 19,360 shows of 26 bands. 12 venue lines did not fit at first, and do since.

Not checked anywhere: the drawing beside the sound, an evening's heat, unit 2.

## What changed after Dray's test

**One change he chose:** King Gizzard changes colors with each album era, eight of them, as the box does today
(`overview/king-gizzard-eras.png`). He was shown both ways and said yes. He has not seen these colors in the scenes
yet.

The rest is small. The look is what he passed:

1. It is faster. The fonts were prepared so that new words draw 2 to 10 times faster. The flight, the moon and the
   rose draw faster. The landing's pieces are made during the flight, the Dial is made ready while a show plays, and
   the artist list no longer lays out 26 bands before it opens.
2. Yellow papers have brown shadows, not olive ones.
3. "Stopped" empties the strip along the foot and "The end" fills it. Before, it stayed where the show was.
4. A name that needs more than one page (a whole show in one file) now turns its page on Playing.
5. A long name in a list is no longer cut for a moment while it grows.
6. Two texts: "Back in a few seconds" when the band changes, and "The version from before is back." after an update
   was undone.
7. The longest band names no longer touch "First time only" while shows are collected.
8. `"replace": true` in an owner's art pack keeps the built-in drawings out in every case.

## Where it departs from the brief

1. **Scenes don't follow "Adding a scene".** They give finished colors instead of an index picture, and they get the
   whole show. The new rule is OV-36, with an example that runs.
2. **30 whole pictures a second, sent by a second thread.** The app runs at 20 and sends boxes. With the app stopped,
   unit 1 held 29.8. `fps_cap` 20 is the way back.
3. **A third class of cost, "heavy".** Many effects take 15 to 30 ms and are still drawn live. No run of frames is
   built ahead any more.
4. **100 ms for a control: nearly.** Of 121 controls on unit 1, 95 in 100 were on the screen within 83 ms, and the
   slowest took 107. The code has become faster since. Build 2 should measure it again.

## Good to know

- `papermoon/` imports nothing from the app. `papermoon/adapter.py` is the one file that knows both sides, and
  `gallery.py` asks for the app's `artpack` if it is there.
- `tools/hands.py` is a small stand-in for the app: every screen, every control, every moment something starts. It is
  meant to be read beside `states.py`, not shipped.
- `tools/data/` holds sample data: 3,073 dates with their venue lines, 610 song names, 26 bands.
- Lines are up to 140 characters, formatted with black.
- No file is larger than 512 KB, except in `overview/`, which is not meant for the repo.
