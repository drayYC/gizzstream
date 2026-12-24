# What it costs

## How to read the numbers

- **Measured** is unit 1, Raspberry Pi 4 Model B Rev 1.5, Python 3.13.5, numpy 2.2.4, Pillow 11.1.0, on 2026-12-23,
  with the app stopped and nothing playing. The time is drawing, dither and packing of one whole picture, in
  milliseconds: middle / slowest in 20 (slowest of 40 for everything but the scenes and the record opening).
- **Guess** is marked as one. It is the time on a stand-in, a computer with Python 3.13 and the same numpy and Pillow,
  times 10. For the 15 scenes whose code is the same as when it was measured, the box was 6.4 to 13.6 times slower, 10
  in the middle. So a guess can be off by a third either way.
- **light** is under 5 ms, **normal** 5 to 15, as you asked. **heavy** is 15 to 30 and still drawn live. That works
  because one thread draws while another sends (OV-46): at 30 a second each has 33 ms of its own. At 20 a second it is
  50.
- **Nothing is built ahead as a run of finished pictures.** What is made ahead are the pieces a picture is laid from,
  and the first picture of a scene. So there is no frame count: the memory is in the second table.

`bash play.sh bench` prints these tables for any box in about two minutes.

## Every picture

| Effect | Measured | Guess | Class |
| --- | --- | --- | --- |
| Dial, right after a Day click | 18.7 / 23.2 |  | heavy |
| Dial, right after a Year click | 24.7 / 43.3 |  | heavy |
| Dial, standing still | 10.1 / 10.3 |  | normal |
| Dial, Day turning | 11.4 / 39.0 |  | normal |
| Dial, the bus driving | 15.8 / 16.1 |  | heavy |
| Travel, taking off | 29.5 / 37.8, older code | about 23 | heavy |
| Travel, on the way | 20.1 / 23.0, older code | about 17 | heavy |
| Travel, landing | 22.8 / 41.8, older code | about 18 | heavy |
| Playing | 8.6 / 8.9 |  | normal |
| Playing, the sign turning | 12.3 / 29.1 |  | normal |
| Playing, the lamp going down |  | about 23 | heavy |
| Holding a button |  | about 11 | normal |
| Keeping a show | 9.7 / 35.1 |  | normal |
| Menu, a knob turning | 18.6 / 28.8 |  | heavy |
| Artists, a knob turning | 21.1 / 29.9 |  | heavy |
| Favorites, a knob turning |  | about 26 | heavy |
| Volume, a knob turning |  | about 28 | heavy |
| Collecting shows |  | about 11 | normal |
| A message, the bus driving | 8.1 / 12.0 |  | normal |
| A message, the moon falling |  | about 12 | normal |
| The record opening | 9.6 / 26.0 |  | normal |
| The song's name over the art |  | about 4 | light |
| Art: Paper rose | 19.5 / 32.3, older code | about 12 | normal |
| Art: Band art | 14.7 / 15.7 |  | normal |
| Art: Tie-dye | 11.7 / 17.8 |  | normal |
| Art: Poured paint | 17.4 / 17.9 |  | heavy |
| Art: Light-show dish | 13.6 / 13.8 |  | normal |
| Art: The drive | 12.1 / 12.8 |  | normal |
| Art: Paper sea | 10.7 / 11.6 |  | normal |
| Art: The works | 18.4 / 18.6 |  | heavy |
| Art: Feathers | 12.4 / 12.6 |  | normal |
| Art: Oscilloscope | 19.9 / 20.1 |  | heavy |
| Art: Paper tunnel | 14.4 / 14.8 |  | normal |
| Art: Kaleidoscope | 14.2 / 14.5 |  | normal |
| Art: Poster rays | 18.2 / 18.4 |  | heavy |
| Art: Donuts | 16.5 / 16.7 |  | heavy |
| Art: Scales | 8.0 / 8.2 |  | normal |
| Art: Bouncing icon | 10.4 / 10.5 |  | normal |

- **Older code** means that this drawing was made faster after the measurement: the number is an upper limit, and the
  guess is for the code in this package. The other measured rows are from the same afternoon, before the fonts were
  prepared (OV-18), so a picture with new words should now be a little quicker than the table says.
- Sending a whole picture took 10.6 to 11.6 ms, 24 at worst. Inside the app you measured 15 to 17.
- In the hands-on test unit 1 showed 29.8 pictures a second over 197 seconds of dialing, flying, menus and art.
  Drawing took 11.2 ms in the middle, 29.7 at the slowest in 20, 94 at worst. The worst were single pictures, most
  likely where something was being made ahead at the same moment. Since then the landing's pieces are made in small
  steps with a rest between them, and on the stand-in the slowest pictures of the landing take a third less.
- The first picture after a knob click is a show nobody has drawn yet. That is what the first two rows time.

## Made ahead, on a thread of its own

| What | Takes | When | Memory |
| --- | --- | --- | --- |
| A show's stage and its first picture | about 70 ms | In the flight, 0.45 s after SELECT | 2.4 MB, and 1.2 more after a minute of playing |
| The same with the pieces for the landing | about 180 ms | The same moment. This is what the landing needs | 9 MB |
| The postmark of a saved show | about 220 ms | While YEAR is held | 30 KB |
| The Dial in new colors | about 40 ms | 1.2 s after Playing starts, for the show that plays | 2 MB, shared by every show in these colors |
| The looks of 26 bands, all at once | about 200 ms | Never at once: `lists.Looks` makes each when its row is reached, about 8 ms | 14 MB once all have been seen, until the list closes |

Every scene, with its first picture. All times are guesses.

| Scene | Takes | Memory |
| --- | --- | --- |
| Paper rose | about 20 ms | 0.8 MB |
| Band art | about 540 ms | 0.6 MB |
| Tie-dye | about 90 ms | 1.8 MB |
| Poured paint | about 1.4 s | 0.3 MB |
| Light-show dish | about 10 ms | 0.3 MB |
| The drive | about 1.1 s | 14.8 MB |
| Paper sea | about 1.1 s | 15.7 MB |
| The works | about 450 ms | 14.2 MB |
| Feathers | about 360 ms | 0.8 MB |
| Oscilloscope | about 20 ms | 0.3 MB |
| Paper tunnel | about 20 ms | 0.3 MB |
| Kaleidoscope | about 20 ms | 0.4 MB |
| Poster rays | about 40 ms | 1.4 MB |
| Donuts | about 90 ms | 1.1 MB |
| Scales | about 90 ms | 0.5 MB |
| Bouncing icon | about 20 ms | 0.4 MB |

At most two scenes are held at once, the one that is on and the next.

## Memory

On the stand-in: 57 MB with Python, numpy, Pillow, the fonts and all show lists loaded; 170 to 190 MB after hours of
random use, and flat from there. 70 to 83 MB of that is in use, the rest is what the allocator keeps.
`MALLOC_ARENA_MAX=1` in the service file saves about 15 MB. Neither unit has been measured. For unit 2 with its 1 GB,
look at this first.

## Not measured

The sound beside the drawing, heat over an evening, unit 2.
