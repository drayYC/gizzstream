# gizzstream: visualizer pass 2 and band graphics (design spec, revision B)

From: Vesper. For: the gizzstream design thread and Dray. Date: 2026-12-16 (revision B, same day).
Scope: the moving art only (ambient scenes, record art, band art). Layouts, menus, fonts, controls and
screen states are untouched. Written against `main` 811c629.

**Revision B replaces revision A of this file on every topic.** It follows Dray's review of revision A.
Where this spec and `SPEC.md` (pass 1) disagree on moving art, this one wins; everything else in `SPEC.md` stands.

**Addendum 1 (same day, after Dray's second note):** the `dvd` scene, the `add` importer that takes any
image as it comes, `ART-SHOPPING-LIST.md`, and ruling VZ-13. They are folded into the sections below.

**(verified)** = I ran it here against the shipped code. **(estimate)** = measure on the box first.

## 0. What changed after Dray's review

| Dray said | What I did |
| --- | --- |
| Will these work on the spinning record? | Yes. Record art is still the home scene's frame at t = 0. Nine of the 19 new scenes can be a record (plus all nine shipped ones); the other ten never are (line art, upright scenes, the bouncing icon, and the painting that is still being made). `frames/records.png`, `review/records-spinning.mp4`. I also tried pressing the band's mark into the record like a picture disc and cut it: the label and spindle sit on the middle of the mark and it does not read at 100 px. |
| Design the graphics using the imagery | A built-in art pack of 22 original drawings (an alligator, a goat, roses, bolts, a turtle, donuts, a banjo, a dagger, a star, a firecracker), used three ways: stencils, parades, and two new wallpaper scenes. Section 6 says what I did not draw and how your own files take those places. |
| Stored locally, fallback in GitHub? | Yes, exactly that. Your files in `~/.gizzstream/art/` come first; the built-in drawings in the repo fill in behind them; a band with neither runs its scenes as today. |
| Gizz: lean into the alligator | An alligator of my own, swimming (4 frames), as a stencil and as two parades; `scales` stays; new `fuzz` (op-art) and `storm` (lightning). |
| Phish: donuts yes; the Pollock one is not well executed; look at Sphere | `rings` stays and leads. `lino` is redone as a real print: a black line that swells and thins, two inks, flecks. The list is now Sphere's four states of matter: solid, liquid, gas, plasma. |
| Dead needs a lot of work | New home scene `tiedye`; `roses` (a wallpaper of roses, bolts, turtles); `storm` for bolts; rose, bolt and turtle art. |
| Billy: back to square one; goats, traditional tattoo style; fold into the scope | New palette (flash red, gold, green on black, cream paper), new accent, `flash` (a sheet of tattoo flash with a goat, rose, dagger, star, banjo), and `strings` is now a mode of the rebuilt scope. |
| Panic: Note Eater or Mikey; Light Fuse, Get Away | `fuse`: fireworks. Firecracker and burst art. The dark of the palette is now deep teal. |
| Keep fire, refine it, general rotation | Rebuilt as a real bottom-up fire. In `GENERAL`. |
| Like Pollock, milk, liquid; refine | `drip` now pours each stroke on over raw canvas; `milk` has a wobbling ring, a core and a warp that changes; `liquid` has a rim where layers meet and more bubbles. |
| Starfield: more 3D | Rebuilt: true perspective, near stars bigger and brighter with streaks, the heading drifts, the field rolls, and it jumps to speed every 38 s. |
| Do way more with the oscilloscope | Rebuilt: a beam on a graticule, brightest where it moves slowest, five figures that change every 24 s (3D knot, rose, pendulum, three traces, figure eight). |
| Good color theory everywhere | Section 3: every palette follows a named rule and is measured; ramps are mixed in OKLab; two palettes and two accents changed. |

Dropped from revision A: the old `roses` rosette, the old `strings`, the radial `fire`, the placeholder
pack (rose, moon, fish, sun, flame, pixel animals), `make_placeholders.py`.

Package contents (CENSUS):

| File | What it is |
| --- | --- |
| `SPEC-VIZ.md` | This file. |
| `gizz_viz2.py` | 19 scenes, the color functions, palettes and eras, the home-scene rule, the next-scene rule. Runs on the shipped engine. |
| `gizz_art.py` | Art packs: manifest reader, image conversion, the overlay, and the commands `add` / `check` / `sheet` / `bench`. |
| `ART-SHOPPING-LIST.md` | For Dray: which images to save for each band and the three commands that put them on a box. |
| `make_art.py` | Draws the built-in pack into `art/` (needs cairocffi on the Mac only; the box never runs it). |
| `art/` | The built-in pack: 5 bands, 10 stencils, 12 sprite files, 203 KB. |
| `bench_viz2.py` | Runs the repo's own `tools/pi_bench.py` with the new scenes added, plus overlay timings. Works on the box today. |
| `render_viz2.py` | Makes `frames/` and `review/`. |
| `frames/` | 27 reference files, panel-converted, each under 512 KB, 3.4 MB in all. |
| `review/` | Mood board and MP4s for Dray. Not for the repo. |

## 1. What I measured

This workspace (x86, 2 cores), numpy 2.5.3, Pillow 13.0.0, `tools/pi_bench.py` unchanged with the new scenes
registered. ms per frame, draw plus conversion to panel bytes.

| Scene | Here (verified) | Unit 1 (estimate) | Class | First frame here |
| --- | --- | --- | --- | --- |
| *plasma (shipped)* | 0.1 | 0.8 measured | light | 0 |
| *trails (shipped)* | 0.5 to 0.6 | 2.3 measured | light | 22 ms |
| `liquid` | 0.2 | 1.5 | light | 0 |
| `milk` | 0.7 to 1.0 | 3 to 7 | light or normal, **bench first** | 28 to 33 ms |
| `scope`, `strings` | 0.7 to 0.9 | 3 to 6 | light or normal, **bench first** | 25 to 29 ms |
| `infinity` | 0.6 to 0.7 | 2.5 to 5 | light | 22 ms |
| `stars` | 0.3 | 2 | light | 0 |
| `fire` | 0.2 | 1.2 | light | 4 ms |
| `drip` | 0.1 | 0.8 | light | 2 ms |
| `storm` | 0.2 to 0.3 | 1.5 to 2 | light | 2 ms |
| `aurora`, `fuzz`, `tiedye`, `roses`, `flash` | 0.1 | 0.8 | light | 0 |
| `lino`, `rings`, `scales` | 0.2 | 1.3 | light | 0 |
| `fuse` | 0.3 | 2 | light | 3 ms |
| `dvd` | 0.1 | 0.8 | light | 0 |
| stencil / parade (overlay) | 0.02 / 0.01 | about 0.1 each | light | |

- Unit 1 estimate = my number times 4 to 7, the ratio this machine shows on the two shipped scenes.
- **Nothing is heavy. No pre-built loops and no new transition frames**, so pre-build memory is unchanged.
- The history scenes build their past in the first `frame()` call, like `trails`; the app already makes that
  call before the clock starts (`anim.warmed_scene`).
- **Seen in the shipped code:** `pi_bench` times the fast `lut565` path, but ambient on the box goes index to
  float RGB to a Pillow image to `to_panel`. Here that costs 0.7 ms a frame for every scene, old or new, so
  about 3 to 5 ms on unit 1 **(estimate)**. It fits the 30 ms budget; I am not asking for a change, and
  `bench_viz2.py` prints it ("ambient picture ms").
- Memory: `drip` keeps its strokes as masks, about 3 MB; a stencil is about 0.2 MB. Fine on 1 GB **(estimate)**.

## 2. The scenes (CENSUS: 19 new or rebuilt; the nine shipped scenes are not edited)

Frames: `frames/<name>-strip.png` (t = 0, 2, 4, 8, 16, 32 s). Motion: `review/new-scenes.mp4`.

General scenes (any band can use them; all are in `GENERAL`):

| Name | Look | Palette style | Record? |
| --- | --- | --- | --- |
| `liquid` | Two layers of flat color pushing into each other, a light rim where they meet, six bubbles that swell, show the other layer and pop | two-layer flats | yes |
| `milk` | Feedback: each frame is the last pulled through a swirl that itself slowly changes; a wobbling ring and a bright core drawn on top | heat | yes |
| `scope` | An oscilloscope: a beam on a graticule, hottest where it moves slowest, with bloom. Five figures, 24 s each, in an order fixed by the show | glow | no |
| `stars` | A 3D starfield flown through: perspective, streaks, drifting heading, slow roll, a jump to speed every 38 s | four tints on black | no |
| `fire` | A fire burning up from the bottom edge: tongues that rise, lean and die back | heat | no |
| `drip` | Action painting: long poured lines and splats laid on piece by piece over raw canvas | canvas, black, white, three band inks | no |
| `storm` | Slow clouds; lightning forks down, flickers and leaves an afterglow; the sky lifts with each strike | dark cloud ramp + bolt ramp | no |
| `aurora` | Curtains of light with fine upright rays, folding and drifting over a line of pines | black to the lead color | no |
| `dvd` | The bouncing-logo screensaver with the wish granted: the band's icon drifts at 30 px a second, changes color on every wall, and lands dead in a corner about every 11 s. The corner goes off: a tint across the screen, three rings and a spray of sparks from that corner, and its corner mark stays lit | four tints on black | no |

Band scenes:

| Name | Band | Look | Record? |
| --- | --- | --- | --- |
| `rings` | Phish | Ring donuts on a field, drifting, turning, breathing (unchanged from revision A) | yes |
| `lino` | Phish | A linocut: bold black lines cut along slow contours, swelling and thinning; two flat inks on paper; flecks of paper showing through | yes |
| `scales` | King Gizzard | Reptile skin (unchanged from revision A) | yes |
| `fuzz` | King Gizzard | Op-art: two sets of fine rings whose centers wander, so moire petals bloom and slide | yes |
| `infinity` | King Gizzard | The scope, leaning on the figure eight | no |
| `tiedye` | Grateful Dead | A spiral tie-dye: wound bands of dye, pleated and bled, with white where the ties held | yes |
| `roses` | Grateful Dead | Wallpaper of the band's art on midnight blue (built in: roses, bolts, turtles) | yes |
| `flash` | Billy Strings | Wallpaper of the band's art on cream: a sheet of tattoo flash (built in: goat, rose, dagger, star, banjo) | yes |
| `strings` | Billy Strings | The scope, leaning on three plucked-string traces and pendulum figures | no |
| `fuse` | Widespread Panic | Fireworks: a rocket climbs, bursts into a shell of sparks that arc, fall and fade | no |

- **Rules kept (verified for all 19):** no per-pixel loops; no float array made in `frame()`; the same `uint8`
  picture from the same seed, full screen and at `Geom.square(200)` and `square(96)`; `frame(t)` in seconds;
  random numbers only in `setup()`.
- **`roses` and `flash` draw the band's sprites**, so when you add your own images to those bands' packs,
  the wallpaper shows yours. A sprite can opt out with `"wallpaper": false`.
- **How `dvd` hits corners.** The whole path is planned in `setup()` from the show's seed. At each wall the
  icon reflects as usual (45 degrees, give or take 6), unless a corner lies ahead at a natural angle (24 to
  66 degrees) and at least 50 px away; then, four times in five, it is aimed dead at it. If 14 s pass without
  a hit the angle window widens. Measured over 60 seeds **(verified)**: a corner every 10.8 s on average,
  95% of waits under 18 s, the longest 24 s, about one bounce in three, all four corners used. The floor it
  bounces on is the progress bar. The icon is the band's `icon` (section 7.4), else a small record.
  Its edges are hard and it moves, so it is on the tearing check list; `speed` is one number.
- **Weakest of the set, my own view:** `aurora` (dark lower half) and `storm` in palettes without a blue.
  Both are off records and easy to drop from a list.

## 3. Color (VZ-3)

Four rules, applied to every palette and every new scene:

1. **Every palette follows a named scheme** (complementary, split-complementary, triad, analogous, or a
   primary pair split by a neutral). `frames/palettes.png` shows all 17 with their hues measured in OKLCH
   on a wheel, so the claim can be checked by eye.
2. **Ramps are mixed in OKLab, not RGB.** An RGB blend between two opposite colors passes through gray-brown.
   An OKLab blend keeps lightness even and hue clean. All new palette styles use it. (The shipped scenes
   keep their RGB ramps so their pixels do not change.)
3. **Opposites never touch in a flat-band palette:** the dark, or a neutral, sits between them
   (`sunburst` already did this; `liquid`, `fuzz` and `tiedye` now do).
4. **Scenes with their own ground use a neutral one** (raw canvas for `drip`, cream paper for `flash` and
   `lino`, black for line art), so any band's inks sit well on it.

Palettes: lead, second, third, dark.

| Band | Palette | Scheme | Changed? |
| --- | --- | --- | --- |
| Billy Strings | 214,44,40 / 236,176,44 / 40,130,112 / 22,16,20 | complementary with a bridge: red and green, gold between | **new** (was pink, cyan, yellow) |
| Widespread Panic | 255,150,30 / 204,62,28 / 250,225,180 / 6,44,54 | analogous warm on its complement | **dark changed** from brown to deep teal, so the oranges glow |
| Phish | 40,150,255 / 255,60,60 / 250,250,250 / 8,20,60 | primary pair split by a neutral | kept |
| Grateful Dead, King Gizzard | by era, section 5 | see `palettes.png` | eras added |
| Dead & Co, JRAD, DSO | shipped | analogous / complementary / split-complementary | kept; they already pass |

Accents (the one band color in the UI):

| Band | Accent | Contrast on black | Hue from AMBER | Changed? |
| --- | --- | --- | --- | --- |
| Billy Strings | 242,84,48 | 6.1:1 | 48 degrees | **new**, to match the flash palette |
| Widespread Panic | 255,104,40 | 7.3:1 | 41 degrees | **changed**: the shipped 255,150,30 sat 21 degrees from AMBER, the color that means "what you are turning". Too close to tell apart at a glance. |
| all others | shipped | 6.1 to 17.7:1 | 43 degrees or more | kept |

This is the one place this pass touches the screens: two accent values. No layout changes.

## 4. Band looks (CENSUS for the five; the other bands are unchanged)

Frames: `frames/band-<Collection>.png` (top: the scenes; bottom: stencils arriving and held, then parades).
Motion: `review/band-<Collection>.mp4`.

| Band | Scenes, most typical first | Deep list | Built-in art |
| --- | --- | --- | --- |
| Grateful Dead | tiedye, roses, storm, liquid, swirl, trails, drip, dvd | stars, milk, trails | stencils: rose, bolt, turtle. Sprites: rose, turtle (2 frames), bolt |
| King Gizzard | nonagon, scales, fuzz, storm, fire, tunnel, infinity, milk, dvd | tunnel, milk, infinity | stencils: alligator, nonagon with a reptile eye. Sprites: alligator swimming (4 frames, two sizes), bolt |
| Phish | rings, lino, liquid, aurora, plasma, stars, drip, dvd | stars, aurora, milk | stencil: three donuts. Sprite: donut (two sizes) |
| Billy Strings | flash, sunburst, strings, liquid, trails, scope, dvd | strings, scope, stars | stencils: goat, banjo. Sprites: goat, rose, dagger, star, banjo |
| Widespread Panic | fuse, liquid, fire, plasma, drip, sunburst, aurora, dvd | fire, milk, stars | stencils: burst, bolt. Sprite: firecracker (2 frames) |
| any other band | shipped list, or `GENERAL` | tunnel, stars, milk, scope | none |

- **Phish's list is the four states of matter** that framed the 2024 Sphere run: solid (`rings`, `lino`),
  liquid (`liquid`), gas (`aurora`), plasma (`plasma`).
- **Consequence to accept (VZ-2): record art changes** for the five bands and for bands with no table
  entry (`GENERAL` grows from 8 to 17). Dead & Co, JRAD and DSO are unchanged **(verified)**.

## 5. Era palettes (VZ-4)

`frames/eras.png`. A show uses the last row whose year is not after its own. Shows with no date (mini
records in menus) use the band palette. Accents never change.

| Band | From | Colors | My read |
| --- | --- | --- | --- |
| Grateful Dead | 1965 | 255,120,20 / 235,40,150 / 120,215,60 / 40,10,70 | ballroom posters |
| | 1972 | 235,35,60 / 255,236,214 / 40,90,235 / 14,16,70 | red, white and blue (shipped) |
| | 1980 | 255,70,60 / 255,205,40 / 30,190,160 / 60,30,140 | lot tie-dye |
| King Gizzard | 2010 | 240,190,40 / 40,160,150 / 200,70,40 / 40,20,30 | garage years |
| | 2016 | 255,60,20 / 255,215,0 / 150,20,60 / 16,6,10 | Nonagon Infinity |
| | 2017 | 255,225,30 / 60,190,90 / 40,130,255 / 20,30,60 | Flying Microtonal Banana |
| | 2019 | 255,110,20 / 190,255,40 / 96,120,30 / 18,12,10 | Infest the Rats' Nest |
| | 2021 | 255,90,200 / 255,220,60 / 70,220,235 / 50,20,90 | Butterfly 3000 |
| | 2022 | 196,255,30 / 255,110,0 / 130,20,210 / 14,8,40 | Omnium Gatherum (shipped) |
| | 2023 | 255,80,0 / 255,200,40 / 150,30,200 / 24,6,30 | PetroDragonic Apocalypse |
| | 2024 | 60,170,255 / 255,215,60 / 235,60,40 / 16,30,70 | Flight b741 |

These are my color readings from memory of the artwork, not sampled from it. Replace any row with an
`eras` list in the band's `ui.json` entry. A `palette` override wins over eras.

## 6. Which scene plays (VZ-5, VZ-6)

**Home scene (VZ-5).** As shipped, except these ten are never a show's home scene and so never its record:
`scope`, `infinity`, `strings`, `stars`, `fire`, `fuse`, `storm`, `aurora`, `drip`, `dvd`. They are thin light on
black, or only make sense upright, or (`drip`) are a picture still being made. They all play in ambient.

**Next scene (VZ-6).** `next_scene()` keeps "one step along the list" as the default and puts three rules first:

| Order | When | Scene |
| --- | --- | --- |
| 1 | the last track of the show starts | the home scene, so Closing lands where Opening began |
| 2 | a track starts and its cleaned title holds a cue word | the cued scene |
| 3 | the track has run 9 minutes | the band's deep list, one per 3-minute melt |
| 4 | otherwise | the next name on the list, as shipped |

Cue words (CENSUS; whole words, lower case, first match wins):

| Words | Scene |
| --- | --- |
| dark star, space, star, stars, cosmic, moon, galaxy, planet, mars | stars |
| lightning, thunder, storm, rain, hurricane, tempest, bolt | storm |
| fire, flame, burn, burning, dragon, hell, inferno, smoke | fire |
| rose, roses, rosalie, scarlet, sugar magnolia, magnolia, bloom | roses |
| sun, sunshine, sunrise, daylight, morning, dawn | sunburst |
| river, water, waves, wave, ocean, sea, lake, flood, tide | ripple |
| wheel, eyes, mirror, nonagon, kaleidoscope, prism | kaleido |
| drums, tunnel, train, truckin, road, highway, run | tunnel |
| wine, oil, honey, slime, ooze, lava, jelly | liquid |
| north, northern, aurora, sky, steam, wind | aurora |

Everything the rule reads is already in `ShowView` plus seconds into the track. `screens.scene_for` already
takes a `name`. A band adds words with a `cues` object in `ui.json`. Set and soundboard are not used:
`ShowView` has no set field at 811c629.

## 7. Band graphics (VZ-7 to VZ-11)

### 7.1 What is drawn, and what is yours to add

The built-in pack is 22 original drawings of generic subjects, in one hand: flat fills and one bold black
line, the manner of tattoo flash. `make_art.py` draws them; nothing is traced or copied.

I did not draw the bands' own marks and I will not: Steal Your Face, the dancing bears, King Gizzard's gator
logo, the Phish logo, the Note Eater, album covers such as I'm In Your Mind Fuzz and Light Fuse, Get Away,
or a likeness of Mikey Houser, who was a real person. Those are specific logos, characters and artworks
that belong to the bands and their artists, and I don't redraw them whatever the music's license says.
The system is built so that this costs you one file each: you put the official image in the band's folder,
`gizz_art.py sheet` shows you how it converts, and it takes its place in stencils, parades and wallpaper.

On King Gizzard specifically: the band released Polygondwanaland as free to copy, including Jason Galea's
artwork toolkit, and offers the audio and cover art of its bootlegger albums for reuse. Other releases are
marked all rights reserved, and a logo is a trademark question that a music license does not settle. I am
not a lawyer. For your own two boxes none of this matters; for the public repo, the built-in drawings
keep the question from coming up.

What to drop in (suggestions; a file each, flat color or one color, transparent background):

| Band | As a stencil | As a sprite |
| --- | --- | --- |
| Grateful Dead | Steal Your Face; a bolt; a skull and roses | a row of bears; a pair of terrapins |
| King Gizzard | the gator logo; a Galea lizard | the gator, small, for the parade |
| Phish | the band logo | (the built-in donut already does the job) |
| Billy Strings | his goat, if he has one you like | goat, in his poster style |
| Widespread Panic | the Note Eater | the Note Eater, small |

### 7.2 Four uses, one set of files

| Use | What the panel shows | Where |
| --- | --- | --- |
| **Stencil** | a one-color shape filled with the running scene shifted half-way round its palette, so the tie-dye runs through the rose in the band's own colors | centered, up to 112 px high |
| **Parade** | a row of 1 to 8 sprites crossing at 2 to 14 px a second with a small bob; frame strips animate (the alligator swims) | top, middle or bottom lane |
| **Wallpaper** | the band's sprites as a drifting sheet | the scenes `roses` and `flash` |
| **Icon** | one shape, in one color that changes on each wall | the scene `dvd` |

- A stencil never shows the image's own pixels, only its outline, so it cannot turn to mush at 160x128, it
  is always in the band's palette, and it has no hard edge in motion.
- Light-on-black scenes (`trails`, `scope`, `infinity`, `strings`, `milk`, `fire`, `aurora`, `storm`) take
  the stencil as a flat glow. `lino` swaps its inks inside the shape. `drip`, `stars`, `fuse`, `dvd` and the
  wallpapers take none.
- Not recommended, with reasons: a mark on the record label (16 px and spinning); a picture disc (tested,
  cut); an intro card on Landing (delays the date and track); anything on Travel (tightest animation).

### 7.3 When it appears

The overlay's clock is seconds since the current scene came on screen, repeating every 80 s.

| Seconds | What happens |
| --- | --- |
| 0 to 10 | Nothing: the caption is up after a track change, and frame 0 must equal the record. |
| 10 to 12 | A stencil develops (colors inside the shape run round the palette and settle). |
| 12 to 38 | It holds while the scene flows through it. |
| 38 to 40 | It dissolves. |
| 44 to 78 | A parade crosses; its speed is raised if needed so it is off screen by 78. |

Never under the caption (stencil above y 118), never over the bar (sprites stop at y 121). Which stencil and
sprite is fixed by the show, track, step and cycle. During a melt the outgoing scene keeps its overlay for
that second. Opening's pre-built frames are untouched: the overlay is silent at t = 0.

### 7.4 The pack on disk

```text
~/.gizzstream/art/<Collection>/pack.json + PNGs     yours; on the card, outside the repo checkout
<repo>/timemachine/ui/art/<Collection>/             the built-in drawings (this package's art/)
```

Per band, your images come first and the built-in drawings follow them, as one pack (so adding a Steal Your
Face keeps the roses and bolts). `"replace": true` in your `pack.json` makes your pack stand alone. One log
line per problem.

```json
{
  "pack": 1,
  "title": "Dray's Dead pack",
  "stencils": [
    {"file": "stealie.png", "size": 106, "scenes": ["tiedye", "swirl", "liquid"]},
    {"file": "bolt.png", "size": 110}
  ],
  "sprites": [
    {"file": "bears.png", "height": 34, "count": 5, "lane": "bottom", "speed": 7, "bob": 2, "gap": 10},
    {"file": "terrapins.png", "count": 2, "lane": "bottom", "speed": 5, "bob": 0, "wallpaper": false}
  ]
}
```

| Field | Kind | Default | Limits | Meaning |
| --- | --- | --- | --- | --- |
| `file` | both | required | a `.png` in the folder, 300 KB, 1024 px a side | the image |
| `scenes` | both | all | scene names | only over these scenes |
| `size` | stencil | 96 | 40 to 112 | height on screen (width capped at 148) |
| `invert` | stencil | false | | for art with no transparency: read light-on-dark as the shape |
| `frames` | sprite | 1 | 1 to 8 | frames side by side, equal widths |
| `height` | sprite | auto | up to 48 | height on screen; auto = pixel art at 2x, other art at 32 px |
| `count`, `gap` | sprite | 4, 12 | 1 to 8, 0 to 80 | how many in the row, pixels between |
| `lane` | sprite | bottom | top, mid, bottom | where the row runs |
| `speed`, `dir`, `bob` | sprite | 8, 1, 1 | 2 to 14, 1 or -1, 0 to 10 | pixels a second, direction, up-and-down |
| `fps` | sprite | 3 | 0.5 to 6 | frame flips a second |
| `colors` | sprite | keep | keep, band, accent | its own colors, the band's four, or the accent alone |
| `outline` | sprite | true | | a 1 px dark outline |
| `wallpaper` | sprite | true | | also used by the band's wallpaper scene |

`pack.json` may also name `"icon": "file.png"`: the shape `dvd` bounces. Without it the first stencil is
used. At most 8 stencils and 8 sprites per band. A bad entry is dropped with one log line; the rest stays.

Source art: a one-color shape (stencil) or flat-color art (sprite), transparent background, 128 to 512 px,
no photos or gradients, no lines thinner than about 1/40 of the height. Conversion happens once, when the
band first plays, in memory: stencils are cropped, scaled and given a 2 px soft edge; sprites are scaled,
cut to 6 flat colors, snapped to exact RGB565 levels, alpha made on or off, and outlined.
**You do not have to prepare anything.** `gizz_art.py add <folder> <Collection> <image>` takes any PNG, JPG,
WebP or GIF at any size: it cuts a plain background away, trims and sizes the picture, writes the sprite
and a stencil made from it (dark art is read as the shape; multi-color art becomes its outline with its
black lines cut back in; add `dark` for art whose lines are navy or another dark color). A checkerboard
background that was saved into the picture is cut too, sets it as the band's icon, and writes the `pack.json` entries **(verified** on Dray's own nine files: PNG, JPG, WebP and AVIF, clear, plain and checkerboard backgrounds). Add `stencil` or `sprite` to make only one.

`gizz_art.py check <folder>` lists problems; `gizz_art.py sheet <folder> out.png` shows every image over
that band's scenes exactly as the panel will.

### 7.5 The gift unit

- The Dead look is the deepest: three eras, seven scenes, `tiedye` as its home, the wallpaper, and the most
  art. With your Steal Your Face file as a stencil on `tiedye`, that is the picture this pass is built around.
- The pack lives in `~/.gizzstream/art/` beside `ui.json`. Menu > Update and a rollback work inside
  `~/gizzstream` and should not touch it **(design thread: confirm against the updater)**. Cloning unit 1's
  card copies it; no extra step.
- New art later, one command from the Mac:

  ```text
  rsync -av --delete ~/gizz-art/ USER@BOX:.gizzstream/art/ && ssh USER@BOX sudo systemctl restart timemachine
  ```

  The brief should wrap this as `tools/art_pack.py push USER@BOX`, running `check` first.
- Space: built-in pack 203 KB **(verified)**; your pack about 1 to 3 MB for five bands **(estimate)**.
- One new `ui.json` key, `art` (default `true`): `false` turns stencils and parades off and leaves the scenes.

## 8. Where it goes in the code (for the brief)

| Shipped file | Change |
| --- | --- |
| `ui/scenes.py` | The 19 classes and helpers; new lists; `NOT_HOME`, `BAND_DEEP`, `DEEP`, `CUES`, `next_scene`. |
| `ui/viz.py` | The OKLab functions and palette styles (`flow`, `flats`, `heat`, `glow`, `tints`, `two_layer`). `show_scenes` takes the home rule; `Scene` and `make_scene` carry the collection (VZ-13). Shipped `Palette.smooth/bands/glow` stay as they are. |
| `ui/theme.py` | Billy Strings and Panic palette and accent; `ERAS`; one function for "the four colors of this show", used by `records.art` and `screens.scene_for`. |
| `ui/screens.py` | `scene_frame` takes an optional overlay: `overlay.index()` on the index image, `overlay.paint()` on the RGB picture, before the caption and bar (`gizz_art.ambient_picture` shows the order). |
| `ui/anim.py` | The overlay is made with the live scene (`_live`), same key, dropped with it. The controller picks the name with `next_scene` when it posts `Ambient`. |
| `ui/settings.py` | Band fields `eras`, `cues`; top-level `art`. |
| new `ui/artpack.py` + package data | From `gizz_art.py` and `art/`. The wallpaper scenes import it. Check `setup.py` ships PNG and JSON. |
| `tools/pi_bench.py` | Loops over `SCENES` already; add the overlay lines from `bench_viz2.py`. |
| new `tools/art_pack.py` | `add`, `check`, `sheet`, `push`. |
| `docs/UI.md` | Bands (eras, cues, new palettes), Adding a scene (palette styles, `NOT_HOME`), a new "Art packs" section. |

Unchanged: renderer, dirty rectangles, tiers, guard, crossfades, pre-building, Opening, Closing, Travel,
Landing, Dial, menus, input.

## 9. Sources: verdicts (CENSUS). Mood board: `review/mood-board.png`

| Source | Verdict | Where it landed |
| --- | --- | --- |
| King Gizzard's world (alligator, nonagon, Mind Fuzz, lightning) | live scenes + art | `scales`, `fuzz`, `storm`, `infinity`, alligator art, eras |
| Jim Pollock | live scene | `lino`: bold black linework over one or two inks, the small flaws of a hand-pulled print |
| Phish's donuts; Sphere 2024 | live scenes | `rings`; the list as solid, liquid, gas, plasma; `aurora` |
| Grateful Dead iconography | live scenes + art | `tiedye`, `roses`, `storm`; rose, bolt, turtle art; your own marks as stencils |
| Billy Strings: goats, traditional tattoo | live scenes + art + palette | `flash`, `strings`; the flash set; red, gold, green |
| Widespread Panic: Light Fuse, Get Away | live scene + art | `fuse`; firecracker and burst |
| Jackson Pollock | live scene | `drip` |
| Liquid light shows | live scene | `liquid` |
| MilkDrop, G-Force | live scene | `milk` (Pillow's mesh warp is MilkDrop's warp mesh, in C) |
| Demoscene | live scenes | `fire`, `stars`, the rotozoomer under `rings` and `scales` |
| Oscilloscope, Lissajous, Spirograph, harmonograph | live scenes | `scope`, `strings`, `infinity` |
| 1960s San Francisco posters | palette only | the Dead's 1965 era; OKLab ramps |
| Copper bars, voxel landscapes | cut | tearing risk; does not read at 160x128 |
| Fractal flames | cut | pre-built only, and `milk` gives the look live |

Research used: momentfactory.com/work/all/all/phish-at-sphere (four states of matter);
jambase.com Sphere recaps (night themes); posterdrops.com and trps.org on Pollock's linocuts;
acousticguitar.com interview (Billy Strings on old-school tattoos: thick bold lines, black shading);
localspins.com (Billy Goats); itsnicethat.com and kinggizzardandthelizardwizard.com/bootlegger (what
King Gizzard released for free use); rollingstone.com (Mikey is Michael Houser).

## 10. Checks on the box, in order

1. **Bench, both units, today** (no build needed). Copy this folder to `~/viz2` on the box:

   ```text
   sudo systemctl stop timemachine
   cd ~/viz2 && ~/tm-env/bin/python bench_viz2.py --repo ~/gizzstream --screen
   sudo systemctl start timemachine
   ```

   Pass: every scene holds 20 fps on unit 1 and 15 fps on unit 2. Paste back the last block. `milk`,
   `scope` and `strings` are the ones to watch.
2. **Eyes on tearing:** `rings`, `scales`, `lino`, `fuzz`, `flash`, `roses` and `dvd` have hard edges that move.
   If one tears, halve its speed (`turn` or `drift`).
3. **Eyes on dark scenes at brightness 0.65:** `fire`, `storm`, `aurora`, `stars`.
4. **After the build:** stencil at 12 s and parade at 44 s; the caption never meets either; Menu > Update
   leaves `~/.gizzstream/art/` alone; unit 2's memory with a full Dead pack.

## 11. Proposed rulings (these replace revision A's VZ list)

| ID | Ruling |
| --- | --- |
| VZ-1 | 19 new scenes as in section 2. The nine shipped scenes are not edited. |
| VZ-2 | New scene lists for the five custom bands and a longer `GENERAL`. Record art changes for those bands and for bands with no table entry; Dead & Co, JRAD and DSO are unchanged. |
| VZ-3 | The four color rules of section 3. Billy Strings gets a new palette and accent; Widespread Panic a new dark and a new accent. New palette styles mix in OKLab. |
| VZ-4 | Era palettes for the Grateful Dead and King Gizzard by show year; accents fixed; `eras` in `ui.json` replaces them; a `palette` override wins. |
| VZ-5 | A show's home scene is never one of the ten named in section 6. |
| VZ-6 | The next ambient scene comes from `next_scene`. `cues` in `ui.json` extends the words. |
| VZ-7 | Band imagery an owner adds lives only in `~/.gizzstream/art/<Collection>/`. The repo ships the engine and a built-in pack of original drawings; it never ships a band's logo, mascot or album art. |
| VZ-8 | Four uses of band art: stencil, parade, wallpaper, icon. No label mark, picture disc, intro card or Travel art. |
| VZ-9 | The overlay clock of section 7.3. |
| VZ-10 | Pack format 1 (section 7.4). Read at first use, converted in memory, never written to. Lookup: owner's images first, then the built-in ones after them, unless the owner's pack says `replace`. |
| VZ-11 | `ui.json` gains `art` (default true), and `eras` and `cues` per band. |
| VZ-12 | No heavy effect and no new pre-built frames. `milk`, `scope` and `strings` are benched before the brief commits to them. |
| VZ-13 | A scene may know which band it is for: `Scene.__init__` and `viz.make_scene` pass the collection (the reference does this with `make_scene2`). Three scenes use it: `dvd`, and the two wallpapers. No shipped scene reads it. |

## 12. Open, pending and seams

**For Dray:**

- Which scenes are still not right. I rebuilt on your notes; the reels show where each one is now.
- VZ-2: records change for your five bands. I recommend doing it now, before the code is shared.
- The two accent changes (Billy Strings, Widespread Panic) are the only thing here that shows on the
  normal screens. Say no and the rest still stands.
- The era colors are my reading; correct any you know better.
- Your own image files for the slots in 7.1, when you want them in.

**Pending (needs the box or the design thread):** the bench on both units; that the updater leaves
`~/.gizzstream/art/` alone; that `setup.py` ships package data; how the controller knows seconds into the
track at a 3-minute melt on Sonos (if it does not, rule 3 is skipped and the list order applies).

**Seams:** `next_scene` runs in the controller; scenes still know only their seed and colors, except the
two wallpaper scenes, which read their band's art pack. The built-in pack is also the test fixture for the
art code. I do not edit the repo.
