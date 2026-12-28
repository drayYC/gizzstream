# The new UI (`timemachine/ui/`)

## What it is

The new UI is a redesign of the Time Machine's screen. A box shows it as "Paper Moon": a cut-paper stage with one lamp
behind it (see "The paper look"). The look it had before is "The earlier look": black, each band gets its own colors,
and every show gets a generated "record" picture, which can also fill the screen as moving art. `"look": "now"` in
`ui.json` brings it back (see "The earlier look"). What both looks share, such as the input, the menus, favorites and
the settings, is described once.

**The box runs it by default: when the option `UI` is `gizz` or the key is missing.** A file that says `classic` keeps
the classic screen. The classic screen uses only the press guard from `input.py`, which ignores a second press of one
button that comes too soon after the first, and the screen flags from `display.py`. The package holds colors, bands,
fonts, 28 art scenes, record art, the dithering that turns pictures into what the panel can show, the input model,
text helpers, every screen as a function, the renderer that shows them with their motion, the app that joins them to
the board, the archive and the players, and the menus. Two classic files changed without changing what the box shows.
In `timemachine/controls.py`, `_getfontsize` can now measure text that has a line break, where a newer `raqm` text
layout refused to, and the panel flags come from `screen_flags` in `display.py`. Fonts, sizes and drawing are the same.
The new UI landed as six builds (GZ-D-021); the sixth added the menus and made `gizz` the default. A later build added
19 scenes, colors by era and a smarter choice of the next ambient scene. A later build made "Paper Moon" the look a box
shows (GZ-D-055).

Everything is a pixel-exact port of the design package in `plans/ui-engine/design/` (`gizz_viz.py` and part of
`gizz_ui.py`). Where code and the design differ on a pixel, the design wins (GZ-D-025). The 19 later scenes are a port
of `plans/viz-scenes/design/` in the same way.

numpy is required. On the Pi it comes from apt (`python3-numpy`).

## Layout

The package is `timemachine/ui/` (GZ-D-022).

| Module | Holds | State |
| --- | --- | --- |
| `__init__.py` | A docstring only. It imports nothing. | exists |
| `theme.py` | Colors, bands, their era palettes and overrides, date format, fonts. | exists |
| `viz.py` | The engine core: random stream, palettes and color styles, geometry, `Scene` base class, panel conversion. | exists |
| `scenes.py` | The 28 art scenes, which scenes each band uses, and which one ambient melts to next. | exists |
| `artpack.py` | Reads the band art (the owner's, then the built-in) for `roses`, `flash`, `dvd` and the overlay. Read only. | exists |
| `overlay.py` | The band's stencil and parade over an ambient scene, on an 80 s clock, and the fade tables they need. | exists |
| `records.py` | Record art, the round record and the cached art of a show. | exists |
| `input.py` | Dial and button input. | exists |
| `text.py` | Text drawing helpers, title cleaning and tape rows. | exists |
| `screens.py` | The screens, as functions. | exists |
| `display.py` | The panel: pushing pictures in blocks, the backlight, the screen flags. | exists |
| `render.py` | The renderer: one thread that draws; in today's look it also pushes and fades the light. | exists |
| `push.py` | The paper look's way of sending: `PaperRenderer` draws while the thread `ui-push` sends. | exists |
| `paper.py` | The paper look's screens: turns the app's posts into pictures drawn by `papermoon/`. | exists |
| `paper_art.py` | Which scenes the paper look's full-screen art may show, and the stops of the drive. | exists |
| `paper_lists.py` | The paper look's lists, questions, messages, Volume, Info, Wi-Fi code and Collecting shows. | exists |
| `papermoon/` | The drawing code of the paper look. See "The paper look". | exists |
| `anim.py` | The requests the renderer takes, and the animation each one runs. | exists |
| `app.py` | The program for `UI: gizz`: the threads and the wiring. | exists |
| `states.py` | The screen state machine, pure: events and a clock in, requests out. | exists |
| `adapters.py` | Links to the rest of the program: archive, players, network, date logic. | exists |
| `settings.py` | Reading and saving `~/.gizzstream/ui.json` (GZ-D-024). | exists |
| `prebuild.py` | The transitions built ahead as panel bytes, and the next ambient scene made ahead, on a thread of their own. | exists |
| `menus.py` | The menus, pure: rows, moving between rows, and what each row emits. | exists |
| `optionsfile.py` | Changing keys in the options file and keeping the rest. Standard library only. | exists |

The option `UI` (`"classic"` or `"gizz"`) chooses the screen (GZ-D-023). See "The app" below.

The folder `timemachine/ui/art/` holds the built-in band drawings: one folder for each of five bands, with PNG files and
a `pack.json`. It has no Python in it. `setup.py` lists every file, so an install carries them.

Each module except `app.py` and `adapters.py` can be imported on its own. Importing draws nothing, reads no font, reads
no art file and touches no hardware. `display.py` loads only the standard library on import; numpy, `viz`, the board libraries and
`gpiozero` load on first use. `app.py` and `adapters.py` are the only two that import outside `timemachine.ui`
(`config`, the players, the updater, `favorites`), so importing them loads `mpv` and the archive code. `controls` and the panel
libraries load when `main` runs. Nothing in the package imports `livemusic`, which builds the classic screen on import.
The one link back from `viz` to `scenes` is made inside `show_scenes` and `make_scene`, so there is no import circle.
`scenes` imports `artpack` inside the methods that need it, so importing `scenes` opens no image. `overlay` imports
`artpack` and `viz`; `anim` and `settings` import `overlay`. Importing `overlay` converts nothing.
`push.py`, `paper.py`, `paper_art.py`, `paper_lists.py` and `papermoon/` are loaded only in the paper look.
`tools/ui_demo.py --look paper` loads `push.py` too: it sends today's screens the paper way.

## Bands

A band is a collection (for example `GratefulDead`). It has a screen name, an accent color, four record colors and a
range of years. The table is `theme.BANDS`.

| Collection | Screen name | Accent (RGB) | Years |
| --- | --- | --- | --- |
| `GratefulDead` | Grateful Dead | 255, 64, 84 | 1965 to 1995 |
| `DeadAndCompany` | Dead & Co | 70, 215, 120 | 2015 to 2026 |
| `JoeRussosAlmostDead` | JRAD | 60, 220, 200 | 2013 to 2026 |
| `DarkStarOrchestra` | DSO | 160, 130, 255 | 1997 to 2026 |
| `KingGizzardAndTheLizardWizard` | King Gizzard | 196, 255, 40 | 2010 to 2026 |
| `BillyStrings` | Billy Strings | 242, 84, 48 | 2012 to 2026 |
| `WidespreadPanic` | Widespread Panic | 255, 104, 40 | 1986 to 2026 |
| `Phish` | Phish | 60, 160, 255 | 1983 to 2026 |

Any other collection still works. Its accent and palette come from its name, so they stay the same on every machine.
A band in the shipped artist list (`timemachine/metadata/artists.json`) gets its name and years from there. `app.main`
hands them to `theme.set_listed` (D-640); `theme.py` reads no file. The name comes from, in order: an override, `BANDS`,
the list, then the derived name. The years follow the same order, then `None`. A listed range may end in `None`: the
band still plays. Colors are not listed: a listed band's accent and palette are still derived from its name.
The derived screen name is the collection name with a space before each capital after the first letter. The accent never lands
near the amber used for "what you are turning" (GZ-D-007). `theme.NEUTRAL` holds the four colors used at boot and for
"All bands".

Billy Strings and Widespread Panic have new looks. Billy Strings is red, gold and teal on near black. Panic is orange,
red and cream on deep teal. Both accents moved off the old pink and orange, so no band accent sits within 40 degrees of
hue of amber (GZ-D-032).

Each band also has a list of scenes (`scenes.BAND_SCENES`). A band that is not in the table uses `scenes.GENERAL`.
Dead & Co, JRAD and DSO keep their lists of four. The other five bands have longer lists, and `GENERAL` has 17 names.
The first name on a show's list is its home scene. It draws the show's record and is the first scene ambient shows.

### The scenes

The 28 scenes are in `scenes.SCENES`. The first nine are the original ones, and their drawing code is untouched. A scene
marked "no" under Home is never a show's home scene, because it is mostly black, only looks right upright or is a
picture still being drawn. It still runs in ambient. They are the ten in `scenes.NOT_HOME`.

| Scene | Look | Home |
| --- | --- | --- |
| `swirl` | Tie-dye spiral arms. | yes |
| `sunburst` | Poster rays that bend and breathe. | yes |
| `plasma` | Slow lava-lamp color. | yes |
| `oil` | Flat blobs with soft edges, like oil on a projector. | yes |
| `kaleido` | Plasma folded into mirrored wedges. | yes |
| `nonagon` | Nine-fold kaleidoscope. | yes |
| `ripple` | Rings from drifting centers. | yes |
| `tunnel` | A wormhole of spiral bands. | yes |
| `trails` | A rose curve whose echoes drift outward and fade. | yes |
| `liquid` | Two layers of flat color pushing together, with a bright rim. | yes |
| `milk` | Each frame is the last one pulled through a changing swirl. | yes |
| `scope` | An oscilloscope beam on a graticule. | no |
| `stars` | A starfield you fly through. | no |
| `fire` | Tongues of fire rising from the bottom. | no |
| `drip` | Poured lines and splats on raw canvas. | no |
| `storm` | Clouds and forked lightning. | no |
| `aurora` | Northern lights over dark pines. | no |
| `dvd` | The bouncing-logo screensaver, bouncing the band's icon. | no |
| `lino` | Bold linocut lines over two flat colors. | yes |
| `rings` | A field of ring donuts. | yes |
| `scales` | Rows of overlapping reptile scales. | yes |
| `fuzz` | Op-art moire from two sets of fine rings. | yes |
| `tiedye` | A spiral tie-dye, white where the ties held. | yes |
| `roses` | A sheet of the band's wallpaper art, drifting. Built-in set: roses, bolts and turtles. | yes |
| `flash` | A sheet of tattoo flash. Built-in set: Billy Strings. | yes |
| `strings` | The scope, leaning on plucked-string traces. | no |
| `infinity` | The scope, leaning on the figure eight. | no |
| `fuse` | Fireworks: a rocket, a burst, then the next. | no |

Five scenes build on their earlier frames at every time: `trails`, `milk`, `fire`, `storm` and `fuse`. Three more
(`scope`, `strings` and `infinity`) do so only in their first two seconds, until their glow has settled. The other 20 give
the same picture at time t whether the scene is new or has been stepped there.

### Colors by era

Some bands looked different over the years. `theme.ERAS` holds a palette for each era of the Grateful Dead and of King
Gizzard. A row is a first year and four colors. A show takes the last row whose first year is not after the show's year.
A show with no year, or a year before the first row, takes the band's palette.

| Collection | First years of its eras |
| --- | --- |
| `GratefulDead` | 1965, 1972 (red, white and blue), 1980 |
| `KingGizzardAndTheLizardWizard` | 2010, 2016, 2017, 2019, 2021, 2022, 2023, 2024 |

`theme.show_colors(collection, date, overrides)` gives the four colors of one show. First match wins: a `palette` in
`ui.json`, an `eras` table in `ui.json`, `ERAS`, the band's palette. The record art and the ambient scene both ask it,
so they never disagree (GZ-D-033). The accent does not change by era. The Travel tunnel keeps the band's own palette.
Every other band has no eras and uses its palette as before. A band's picture with no date (the artist list) draws the
first scene of its list that is not in `NOT_HOME`, in the band's palette.

`eras` in `ui.json` replaces the built-in table for that band. It is 1 to 32 rows of a whole year (1 to 9999) and four
colors, with no year twice. This one gives Phish a new palette from 2009:

```json
{
  "Phish": {
    "eras": [
      [1983, [[255, 120, 20], [40, 160, 255], [250, 250, 250], [8, 20, 60]]],
      [2009, [[60, 200, 120], [255, 220, 60], [240, 240, 240], [10, 30, 30]]]
    ]
  }
}
```

`cues` in `ui.json` adds words that send ambient to a scene when a track title holds them. It is 1 to 64 rows. A row is
1 to 32 words, or phrases, and a scene name. The words are compared as a title is: lower case, with anything but letters
and digits as one space, so `"St. Stephen"` matches. A word matches only whole, so `rose` does not match `rosebud`. The
owner's rows are tried before the built-in `scenes.CUES`. This one sends two Phish songs to scenes:

```json
{
  "Phish": {
    "cues": [
      [["harry hood", "fluffhead"], "rings"],
      [["tweezer"], "stars"]
    ]
  }
}
```

One bad row drops the whole field with one log line, and the band's other fields stay.

### Overrides

An override replaces a band's values, field by field. It is a mapping keyed by collection:

```json
{
  "Phish": {
    "name": "Phish",
    "accent": [60, 160, 255],
    "palette": [[40, 150, 255], [255, 60, 60], [250, 250, 250], [8, 20, 60]],
    "scenes": ["ripple", "tunnel"],
    "years": [1983, 2026]
  }
}
```

- Every field is optional. A field that is left out, `None` or empty keeps its normal value. `eras` and `cues` are
  two more fields; see "Colors by era" above.
- `gel` is one more: seven colors, light to dark. Only the paper look reads it (see "The paper look").
- It works for known bands and for unknown ones.
- Colors may be lists; they come back as tuples. The mapping and the built-in table are never changed.
- Functions that take it: `theme.band(collection, overrides)` for name, accent and palette;
  `theme.year_range(collection, overrides)` for years; `theme.show_colors(collection, date, overrides)` for the colors
  of one show; `scenes.band_scenes(collection, overrides)` and `viz.show_scenes(collection, date, overrides)` for
  scenes. The controller passes the band's `cues` to `scenes.next_scene`.
- A scene name in an override is not checked when `theme` reads it. `viz.make_scene` raises `KeyError` for a name that
  does not exist. `settings.py` checks the names (and the colors) before they get there; see "The app".

`scenes` and `cues` take the names of either look, and what the owner wrote stays in the file as written. A name in
neither look drops the field. The names only the paper look draws are `scenes.PAPER_ONLY`:

| Name in `ui.json` | Today's look | Paper look |
| --- | --- | --- |
| `swirl`, `plasma`, `roses` and the other old names | itself | what `program.OLD` says |
| `tiedye`, `liquid`, `kaleido`, `tunnel`, `scope`, `scales` | today's scene | the paper scene |
| `rose`, `art`, `dish`, `drive`, `sea`, `works`, `feathers`, `rays`, `donuts`, `bounce` | skipped | itself |
| in neither table | the field is dropped | the field is dropped |

In today's look `scenes.band_scenes` skips those names (a list left empty gives the band's own) and `scenes.cue_for`
skips a row whose scene is one of them, so a later row can still answer.

The app fills this mapping from the `bands` key of `~/.gizzstream/ui.json` (`theme.set_overrides`), so adding a band
needs no code. With no mapping set, every function gives the built-in values.

## Adding a scene

A scene is a class that draws one picture per frame, from the time in seconds. The rules below are for today's look.

A scene of the paper look is a class in `timemachine/ui/papermoon/`, named in `program.SCENES` and `program.NAMES`;
one that today's look has no name for also goes into `scenes.PAPER_ONLY`. Its picture depends only on the show and on
`t`, never on what it drew before (OV-36). Poured paint (`liquid`) is the one that keeps what it poured.

- A scene returns an 8-bit **index** image: which of 256 palette entries each pixel shows.
- `setup()` runs once. It builds the tables: angles, distances, sine tables. `self.g` is the pixel grid and `self.rng`
  is a random stream seeded from the show. `self.collection` is the show's band (for example `Phish`), set before
  `setup()` runs, so a scene can look up that band's art. It is `""` when a scene is made with no band (GZ-D-042).
- `frame(t)` runs on every frame. It does a few whole-array adds and table lookups, then returns a `uint8` array of
  shape `(h, w)`.
- The palette is `self.pal`. One lookup turns indexes into the dithered colors the panel shows.

The helpers you need are public in `timemachine.ui.viz`:

- `u8(a)` wraps numbers to 0..255 as `uint8`.
- `phase(a)` turns radians into 0..255.
- `sin_lut(amp)` is a 256-entry sine table of `uint8` offsets.
- `time_phase(t, rate)` turns time into a phase step.

The palette comes from the show's four colors. `Palette.bands(colors)` and the other `Palette` methods are the original
ones. The newer scenes use color styles, plain functions in `viz` that mix in OKLab, so a ramp keeps an even lightness
and does not go muddy. Each takes the four colors and gives a `Palette`:

- `flow(colors)`: a smooth ramp that wraps round.
- `flats(colors)`: flat bands with soft edges.
- `heat(colors)`: black, then the colors from dark to light, then near white. For a value that fades.
- `glow(colors)`: black to the two lightest colors to white. For line art.
- `tints(colors, bands=4)`: `bands` blocks, each running from black up to one color and on to near white. For particles
  that keep their own color while they fade.
- `two_layer(a, b, rim)`: flat bands of the colors `a` in the first half and of `b` in the second, with the `rim` color
  at the join of each.

`viz.glow` is a function. `Palette.glow` is a method of the original scenes, and it has not changed.

Here is a complete scene. Save it as a module and it runs as it is.

```python
import numpy as np

from timemachine.ui.viz import Palette, Scene, phase, sin_lut, time_phase, u8


class Checker(Scene):
    """A checkerboard that scrolls and wobbles."""

    name = "checker"

    def setup(self):
        g = self.g
        # Tables are built once, here. No random numbers are needed, but any drawn here keep their order.
        self.base = u8((np.floor(g.x * 4) + np.floor(g.y * 4)) * 128)
        self.wave = phase(g.r * 6)
        self.sway = sin_lut(24)
        self.pal = Palette.bands(self.colors)

    def frame(self, t):
        # Only integer work here: table lookups and uint8 adds.
        out = self.base + self.sway[self.wave + np.uint8(time_phase(t, 0.6))]
        return out + np.uint8(int(t * 20) & 255)
```

A scene does not register itself when it is imported. To use it, add it to `SCENES`, and to `GENERAL` or to a band's
list in `BAND_SCENES`, both in `timemachine/ui/scenes.py`:

```text
SCENES["checker"] = Checker
```

If the scene is mostly black, only looks right upright or is a picture still being drawn, also add its name to
`NOT_HOME`. Then it still runs in ambient but is never a show's home scene or a record. A band's list may hold the name
anywhere, because the home scene is picked only from the names not in `NOT_HOME`.

Rules for a scene:

1. No per-pixel Python loops.
2. No float arrays made in `frame()`. Python floats and numpy scalars are fine, and so is writing into a buffer made in
   `setup()`.
3. It must work for any `Geom`: the full screen (`Geom()`, 160 by 128) and the square texture
   (`Geom.square(200)`, used for record art).
4. A scene that reads band art imports `timemachine.ui.artpack` inside `setup()`, never at the top of the file, so
   importing `scenes` reads no image.

Draw random numbers only in `setup()`. Their order fixes every later value, so moving one changes the art of every show.

### What the scenes build decided

- **GZ-D-030.** There are 19 new scenes next to the original nine. The nine are not edited. Each new one is ported from
  the design package and matches its frames.
- **GZ-D-031.** Grateful Dead, King Gizzard, Billy Strings, Widespread Panic and Phish have new lists, and `GENERAL` is
  longer. Dead & Co, JRAD and DSO are as before.
- **GZ-D-032.** The new color styles are in OKLab, and Billy Strings and Panic have new palettes and accents.
- **GZ-D-033.** The Grateful Dead and King Gizzard have a palette for each era. Accents stay. `ui.json` can replace the
  table.
- **GZ-D-034.** A show's home scene is never one of the ten in `NOT_HOME`.
- **GZ-D-035.** `scenes.next_scene` picks what ambient melts to, and `cues` in `ui.json` add words for it.
- **GZ-D-036.** The owner's own art stays on the card, in `~/.gizzstream/art`. The repo holds original drawings only: no
  band's logo, mascot or album art.
- **GZ-D-039.** Band art is a folder `<Collection>/` with a `pack.json` (format 1) and the PNG files it names. The box
  reads `~/.gizzstream/art` first, then the built-in `timemachine/ui/art`, once, on first use. A change shows after a
  restart. Nothing is ever written there. `roses` and `flash` draw the show's band's sprites and fall back to their
  own set. `dvd` bounces the band's icon, else a stencil, else a small record. `"replace": true` in the owner's
  `pack.json` keeps the built-in drawings out. A bad file or entry is skipped with one log line.
- **GZ-D-037, GZ-D-038.** The stencil and the parade, and the 80 s clock that times them; see "Art packs".
- **GZ-D-040.** `ui.json` gains the band fields `eras` and `cues`, and the `art` switch (see "Settings").
- **GZ-D-041.** No heavy effect and no new pre-built frames. A new scene's `frame()` may take at most twice what the
  design's takes.
- **GZ-D-042.** A scene knows its band: `Scene.collection`, passed on by `make_scene`.

## Input model

Both looks read the input the same way. `input.py` turns raw presses and turns of the knobs into a few clear events.
The screens will read those events. It uses the standard library only, so the classic screen can load it without delay.

It handles eight controls that can be pressed: Select, Play/Pause, Stop, FFwd, Rewind, and the Month, Day and Year
knobs (they press in). It also handles the turning of the three knobs.

### The seven kinds of event

| Kind | When it comes |
| --- | --- |
| `press` | A control with no hold on this screen goes down. It comes at once. |
| `tap` | A control with a hold is let go before 0.7 s. |
| `hold` | A control with a hold has been held for 0.7 s. It comes once. Letting go afterwards does nothing. |
| `repeat` | FFwd or Rewind is still held, every 0.5 s after the `hold`. |
| `hold_progress` | From 0.25 s to 0.7 s of a hold, on every tick (20 times a second). It says how far the hold bar is filled, from 0 to 1. |
| `hold_cancel` | A control is let go between 0.25 s and 0.7 s. The bar goes away, and a `tap` follows. |
| `turn` | A knob moves one click, up or down. Pressing a knob can also send a `turn` that takes back clicks it caused. |

### The timings

| Time | What it does |
| --- | --- |
| 30 ms | Bounce. The contact must stay still this long before the board reports it. Every button has it. |
| 120 ms | A second press of the same button this soon after the first is ignored. |
| 0.25 s | The hold bar starts. |
| 0.7 s | A hold fires. Before it, letting go is a `tap`. |
| 0.5 s | The gap between `repeat` events. |
| 150 ms | Knob press guard. Clicks in the 150 ms before a knob is pressed are taken back. Clicks while it is down, and for 150 ms after, are ignored. |
| 60 ms | Reverse filter. A click the other way within 60 ms of the last click is dropped, because it is probably a bounce. |

A time that is exactly on the edge counts as inside it.

### What the app gives the model

The app gives two small functions.

- The hold policy. It is asked at press-down: does this control have a hold on the current screen, and what is its label
  (for example `HOLD: RANDOM SHOW`)? Answer `None` for no hold.
- The screen token. It is any value that can be compared with `==`. The model stores it at press-down and checks it again
  at release. If the screen changed in between, the press belongs to the old screen and gives no `tap`.

Both functions run while `GpioInput` holds its lock, so they must be quick. They must not wait for anything, and they
must not call back into `GpioInput`. If one fails, `GpioInput` logs the error and carries on: no hold, or the token
`None`. The model itself does not catch the error.

Every event of a press carries the token from press-down, so the app can ignore an event whose screen is gone. A hold
that fires after the screen changed still arrives, with the old token.

### Ending the hold bar

The bar stays up until the app is told it is over. Any other event of the same control ends it: a `hold`, a
`hold_cancel` or a `tap`. A screen change ends it too. Then the release gives no event at all, so the app must remove
the bar itself.

### Connecting it to the board

`GpioInput` connects the model to the real knobs and buttons. The board must have run `setup_knobs` and `setup_buttons`
first, or `GpioInput` raises an error and changes nothing. It sets `when_pressed` on the eight buttons, which replaces
the classic ones. The classic `when_held` lines must not be connected beside it, or a hold would act twice. Events wait
in a queue, which the app's main loop reads. Callbacks never wait and never call the player.

## The earlier look

This is what a box showed before "Paper Moon": a black screen, one accent color per band, record art and 28 art scenes.
`"look": "now"` in `~/.gizzstream/ui.json` switches it on: run `~/tm-env/bin/python tools/ui_look.py now` on the box
(see "Switching it on"). Where this file says "today's look", it means this one. These sections describe it:

- [The scenes](#the-scenes)
- [Adding a scene](#adding-a-scene) and [What the scenes build decided](#what-the-scenes-build-decided)
- [Screens](#screens)
- [Which scene ambient shows next](#which-scene-ambient-shows-next)
- [Pre-built transitions](#pre-built-transitions)
- [Timing the engine](#timing-the-engine-with-toolspi_benchpy) and [The parity fixture](#the-parity-fixture)

Bands, the input, the app, the settings, the menus, favorites, the phone page and art packs belong to both looks.

## Screens

`timemachine/ui/screens.py` holds every screen of the earlier look as a pure function. The same arguments give the
same 160x128 RGB picture. A screen never reads the archive, the player or the clock. Time and turn of the record are
arguments. The caller runs `viz.to_panel` on the finished picture. Only `render.py`, `anim.py`, `prebuild.py` and
`states.py` import `screens.py`; the classic screen does not.

Every state of the design has a reference picture in `test/reference/ui/`. Each docstring in `screens.py` names its
states and its reference pictures.

| State | Function | Reference pictures |
| --- | --- | --- |
| Starting up, Loading, Shutting down, Restarting | `boot` | `S01-boot-wifi`, `S01b-boot-wifi-slow`, `S02-loading`, `S13c-shutting-down`, `S13d-restarting` |
| Collecting shows | `collecting` | `S03-collecting` |
| Dial, with the year range | `dial` | `S04a-dial-first-run`, `S04b-dial`, `S04b2-dial-rolling`, `S04c-dial-noshow`, `S04d-dial-noyear`, `S04e-dial-while-playing`, `S04f-dial-today`, `S04g-dial-all-bands`, `S04h-dial-two-bands`, `S15-dial-year-range` |
| Fetching a show, Random show | `travel`, `travel_years` | `S05-travel`, `S09-travel-random` |
| Select to Playing | `landing` | strip `A3-landing` |
| Playing, Paused, Stopped, End of show | `playing`, `playing_ui` | `S06a-playing`, `S06b-playing-sonos`, `S06c-playing-generic`, `S06d-playing-noband`, `S06e-seek`, `S06f-offline`, `S07a-paused`, `S07b-stopped`, `S07c-ended` |
| Holding Play/Pause | `hold_bar` | `S06g-hold` |
| Ambient art, and the way in and out | `ambient`, `opening`, `closing`, `scene_for`, `scene_frame` | `S20a-ambient`, `S20b-ambient-title`, `S20c-ambient-gizz`, strips `A13-opening`, `A14-closing` |
| Tapes of a date | `tape_list` | `S08-tape-list`, `S08b-tape-list-stars`, `S08c-tape-list-stars-5sel`, `S08d-tape-list-stars-0sel` |
| Menu | `main_menu` | `S10a-menu`, `S10b-menu-scrolled`, `S10c-menu-end` |
| This day list | `main_menu` (titled `This day`) | `S22a-this-day`, `S22b-this-day-scrolled` |
| Volume | `volume` | `S23a-volume`, `S23b-volume-zero` |
| Bands of a date | `main_menu` (titled `Bands`) | `S24a-band-pick` |
| Artist and Speaker lists | `list_menu` | `S11a-artist`, `S11b-artist-scrolled`, `S16a-speaker-searching`, `S16b-speaker`, `S16c-speaker-none` |
| Switching band | `switching` | `S11c-switching` |
| Info | `info` | `S12-info` |
| Shut down?, Restart? and Set up Wi-Fi? | `confirm` | `S13a-confirm-shutdown`, `S13b-confirm-restart`, `S13e-confirm-wifi` |
| Short messages | `notice` | `S16d-speaker-set`, `S17-sonos-missing`, `S18-fetch-failed`, `S19-no-wifi` |
| Wi-Fi setup: QR and name | `setup_qr`, `setup_text` | `S21a-setup-qr`, `S21b-setup-text`, `S21c-setup-qr-menu` |
| Wi-Fi setup: status | `boot`, `notice` | `S21d-setup-phone`, `S21e-setup-joining`, `S21f-setup-joined`, `S21g-setup-failed`, `S21h-setup-refused`, `S21i-setup-leaving`, `S21j-setup-trying`, `S21k-setup-cable` |

Two more strips are drawn by functions above: `A1-record-spin` by `playing`, and `A12-reel-roll` by `dial`. That is 68
pictures and 6 strips (the files in `test/reference/ui/screens/` and `anim/`).

### The two views

A screen is given a view, never the archive. Both are frozen dataclasses in `screens.py`.

- `ShowView` is one show and its playing state: `collection`, `date` as `(month, day, year)`, `venue`, `track` (the raw
  title; the screens clean it), `n` and `N` (position of the track, and tracks in the show), `frac` (progress through
  the track, 0 to 1), `sbd`, `flac`, `room` (a Sonos room, or empty for the box's own jack), `offline`, `tapes` (over 1
  is shown on the Dial), `year_text` (a range such as `1977–79`, in place of the year) and `bands` (bands with a show on
  the date, default 1; 2 or more is shown on the Dial in place of the tape count).
- `RowView` is one row of a menu: `text`, `value` (the second line of `main_menu`), `kind` (`item`, `back`, `muted` or
  `searching`), and for `list_menu` a mini record made from `collection`, `palette` and `scene`.

Missing or odd values do not raise. A `frac` that is `None` counts as 0. A `venue` that is `None` or empty shows
`Venue unknown`. An empty list of rows draws the frame and the title.

### Scenes: make one, keep it, pass it in

`scene_for` makes a new scene on every call. It keeps no cache. Most scenes give the same picture for the same time
either way. `trails`, `milk`, `fire`, `storm` and `fuse` build on their earlier frames, and `scope`, `strings` and
`infinity` do in their first two seconds, so a new scene at every frame would look wrong. It colors the scene with `theme.show_colors`, so a show's scene has its era's colors. The
exception is a scene asked for by name at step 0, which is the Travel tunnel: it keeps the band's own palette.

So the caller makes a scene once when a screen starts, keeps it while that screen is shown, and passes it as `sc` to
`travel`, `opening` and `ambient`. The renderer does this (see Rendering below).

### Text in screens

- Every text a caller gives is made one line first (`text.one_line`). A line break or control character becomes one
  space, because `raqm` raises an error on a line break and archive titles can hold one.
- Long text is cut with `…` so that nothing leaves the picture. Where the design had no rule, a limit was chosen. The
  venue on Playing is one line. On the Dial it is two lines.
- Track titles are cleaned by `text.clean_track(title, n)`: it removes web addresses, a file ending such as `.flac`, a
  file-name prefix such as `gd1977-05-08d1t02`, and a leading track number such as `03` or one equal to the position. An empty title
  or `Untitled` becomes `Track n`. A title that looks fine is left alone.
- Track titles are also cleaned of a bare file code or identifier (`Track n`), disc and track codes (`d1t03`),
  durations (`4:32`), web sites and bracketed source notes (`(sbd)`, `[aud]`, `- AUD`). Musical brackets such as
  `(Part II)` and `>` stay. The same cleaning runs on the titles sent to a Sonos queue.
- A Tapes row names the kind of recording (`SOUNDBOARD`, `MATRIX`, `AUDIENCE`, `FM`, `WEBCAST`, or `RECORDING` when
  unknown). Under it, a tape with reviews shows 5 drawn stars (full, half or empty, rounded to the nearest half) and
  the review count, then the rest of the name. A tape with no rating shows no stars.
- Chips on Playing: `SBD` for a soundboard, `MTX` for a matrix. `FLAC` shows only when the Sonos room was sent FLAC
  files. When the screen is short of room the chips drop in this order: `FLAC`, `MTX`, `SBD`.

### Look at the screens

Render every screen and strip, compare each with its reference, and write the pictures. Run it from anywhere:

```text
~/.venvs/gizzstream/bin/python tools/render_screens.py
```

By default it writes to `./ui-renders/` (git ignores it). `--out DIR` chooses another folder.

- `DIR/screens/<name>.png` and `DIR/anim/<name>-strip.png`, converted for the panel as the references are.
- `DIR/contact-sheet.png`: all screens at 3 times size, with their names.
- `DIR/diff/<name>.png` for each picture that differs at all: reference, new and the difference made 8 times brighter,
  side by side.
- One line for each screen and strip: the largest channel mean and the number of clearly different pixels (for a strip,
  its worst frame). A line that fails the comparison is marked.

It deletes nothing, and it exits 0 even when it finds differences: it is a viewer, and the tests judge. It refuses to
write `--out` inside `test/`.

### Update a reference

References change only by command, after you have looked at the difference picture.

```text
~/.venvs/gizzstream/bin/python tools/render_screens.py --update-references
~/.venvs/gizzstream/bin/python tools/render_screens.py --update-references S06a-playing A3-landing
```

- Without names, it rewrites only the references that fail the comparison. A missing file or a wrong size fails.
- With names, it rewrites those of the named ones that differ at all. A name that is unknown stops it before anything is
  written.
- A reference that is identical is never rewritten. With `raqm` off, `--update-references` refuses to run.

### The `raqm` text layout is needed

The references were drawn with Pillow's `raqm` text layout. Without it the text spacing differs, so the tests cannot
compare. They then **fail** with one message that says what to install. They never skip. Check it:

```text
~/.venvs/gizzstream/bin/python -c "from PIL import features; print(features.check('raqm'))"
```

It must print `True`. On a Mac: `brew install fribidi`. See `DEVELOP.md`.

## Fonts and licences

The fonts are in `timemachine/fonts/` and load through `theme.DISPLAY(size)`, `theme.TEXT(size, weight)` and
`theme.LABEL()`. A missing file raises `OSError`; there is no fallback.

| File | Family | Use |
| --- | --- | --- |
| `LeagueGothic-Regular.ttf` | League Gothic, by The League of Moveable Type | `DISPLAY`: big dates and years |
| `Inter-Bold.otf` | Inter, by Rasmus Andersson | `TEXT(size, "Bold")`, and `LABEL()` at size 11 |
| `Inter-SemiBold.otf` | Inter | `TEXT(size)`, the default weight |
| `Inter-Medium.otf` | Inter | `TEXT(size, "Medium")` |

Both families are under the SIL Open Font License 1.1, a Latin subset. The texts are in
`timemachine/fonts/licenses/` (`LeagueGothic-OFL.txt` and `Inter-OFL.txt`).

The paper look has six more files in the same folder. Its drawing code loads them by name (`papermoon/letters.py`,
`papermoon/favorites.py`), not through `theme`.

| File | Family | Use |
| --- | --- | --- |
| `PaperMoonCut-Black.ttf` | Paper Moon Cut, a modified Londrina Solid | The date, titles, big numbers |
| `PaperMoonCut-Regular.ttf` | Paper Moon Cut | Song names, the rows of lists |
| `SofiaSansCondensed-Bold.ttf` | Sofia Sans Condensed | Venue, second lines, foot lines |
| `SofiaSansCondensed-850.ttf` | Sofia Sans Condensed | Capitals: band line, sign, button names, hold strip |
| `SpecialGothicExpandedOne.ttf` | Special Gothic Expanded One | The postmark of a favorite |
| `SpecialGothicCondensedOne.ttf` | Special Gothic Condensed One | The postmark of a favorite |

All are under the SIL Open Font License 1.1. In `licenses/`: `PaperMoonCut-OFL.txt`, `SofiaSansCondensed-OFL.txt`,
`SpecialGothicExpandedOne-OFL.txt` and `SpecialGothicCondensedOne-OFL.txt`. The three older fonts in the same folder
(`ariallgt.ttf`, `DejaVuSansMono-Bold.ttf`, `FreeMono.ttf`) are not covered by those texts. See
`timemachine/fonts/README.md`.

## Rendering

`render.py` is the renderer, `anim.py` holds the requests it takes, and `display.py` is the panel. The classic screen
does not use them. The app (`app.py`, see "The app") posts to the renderer and is its only caller.

### One thread draws

In today's look one `Renderer` thread, named `ui-renderer`, is the only code that draws and the only code that pushes
to the panel. Nothing else may touch the panel while it runs. The loop is only "wait, then do the next step".

These methods may be called from any thread. Each takes one short lock that guards only assignments. Nothing is drawn,
pushed, logged or called back while the lock is held.

| Method | Does |
| --- | --- |
| `Renderer(display, clock=time.monotonic, fps_cap=20, on_slow_scene=None, on_error=None, on_shown=None)` | Makes it. `fps_cap` is limited to 1..20. |
| `start()` | Starts the thread. A second `start()` does nothing. |
| `stop(timeout=2.0)` | Ends the thread after the frame in hand. Safe to call twice. Called on the renderer thread it returns `False`. Later posts are ignored. |
| `post(request, knob=False)` | Show this now. `knob=True` marks a change the user's hand made; it is never crossfaded. A post before `start()` is kept. |
| `hold(text)` | Lay the hold bar over what is shown. It fills over 0.45 s. |
| `release()` | Take the hold bar off. |
| `sleep()` | Fade the light out over 0.6 s, then draw nothing. |
| `wake(request=None)` | Draw the newest request, then fade the light in over 0.3 s. |
| `stats()` | The tier and the numbers of each animation, as a dict. |

There are three slots: the picture, the hold bar and the light. A new value replaces one that was not read yet. Of
several posts before the next round, the last is drawn.

`on_slow_scene(name, fps)`, `on_error(name, error)` and `on_shown(request)` run on the renderer thread. They must return
quickly. They may call `post`. `on_shown` is called once per request that began, after the first push of its own frame
got through (not a crossfade frame, and not while the light is out). The app uses it to learn that the Restart screen
is on the panel before it reboots.

### Two ways of sending

The setting `look` chooses one at start.

- `now`: `render.Renderer`, one thread, as above. This is the earlier look.
- `paper` (the default): `push.PaperRenderer`, a `Renderer` with the same methods (GZ-D-049). `ui-renderer` draws
  each picture into a canvas in memory. A second thread, `ui-push`, sends it to the panel as one whole picture.

In the paper look:

- After `start()` only `ui-push` calls the `Display`: the pushes, the light and the resend.
- There is one place for a picture. The drawing thread waits, 1 s at most, for the picture before to be gone, so
  nothing queues up.
- `on_shown` runs on `ui-push`. `on_slow_scene` and `on_error` still run on `ui-renderer`.
- A push that fails is tried again after 1 s, until it goes through or a newer picture is sent. Once the panel is
  dark it is not sent again.
- A fade up waits until its picture is on the panel. A fade out waits until the pictures before it have been tried.
- `stop()` waits for both threads. Called on either of them it returns `False`, and both still end.

### A finished picture

`anim.Frame` can carry `packed`: a (128, 160) array of 16-bit RGB565 pixels, in either byte order. It is sent bit for
bit, with no dither, in both ways of sending. It goes as one whole push, and `image` is ignored and may be `None`. The
renderer keeps a copy of the array. Under the hold bar only the pixels the bar changes are dithered. An array of
another shape or type is a drawing error (`ValueError`). The paper look's screens make such frames (see "The paper
look"); today's requests make none.

### The requests

A request is a frozen, cheap object. Build it on any thread. The renderer makes the scene and draws on its own thread.

The table is today's look. In the paper look the app posts the same requests, and some of them are drawn another way
(see "The paper look").

| Request | Shows |
| --- | --- |
| `Static(name, draw)` | One picture from `draw()`: menus, notices, info, confirm, the tape list. The box sleeps afterwards. |
| `Boot(title=("TIME","MACHINE"), status="Connecting to Wi-Fi", sub="This can take a minute", collection=None)` | The boot screen. With `collection` it is the switching screen and the other arguments are unused. A boot after a boot carries on. It runs on. |
| `ShutDown()` | See below. |
| `Collecting(collections, done, count=None, order=())` | The collections being read. `done` names the band the loader has reached; the record on show steps to it one band every 0.15 s (`COLLECT_STEP`), never past it, and its angle is kept across posts. `order` names the bands in the order the loader reaches them. No crossfade in. |
| `ListMenu(title, rows, sel, acc, current=None)` | A list menu. While a row is `searching` its dots run at 2.5 frames a second. |
| `Dial(show, show_days, year_counts, hot=None, direction=1, **dial_options)` | The date reels. A change of the hot part rolls over 3 frames. A detent less than 100 ms after the one before shows its end at once. A year range does not roll. `dial_options` include `combined` (`{year: shows}` over all bands, or `None`): the years footer then spans those years for every date, with dimmed neutral bars (see "Years footer" below). |
| `Travel(show, from_year)` | The time tunnel. It runs on. |
| `RandomTrip(show, years)` | A trip through 20 given years, then 12 eased ones, then `Travel`. The chip says `RANDOM SHOW`. |
| `Landing(show)` | The landing, 16 frames, then `Spin(show)`. It waits until a running `Travel` has run 24 frames. |
| `Spin(show, state="play", seek=None)` | The spinning record. A still picture unless `state` is `play`. A playing `Spin` of the same show carries on the run, so the record never stops on a progress update. |
| `Opening(show)` | The art opening, 22 frames, then `Ambient(show)`. |
| `Ambient(show, step=0, caption=False, scene="", warm=None)` | The moving art. A new `step` melts in over 20 frames. `scene` names the scene of that step; it is `""` at step 0, the home scene. `warm` is a holder with that scene already made (see "Pre-built transitions"); it takes no part in equality. `caption=True` fades the caption in over 6 frames, holds 6 s and fades out over 6. |
| `Closing(show)` | The art closing, 12 frames, then `Spin(show)`. |

Each request names what follows it. A new post takes over on the next round. Four posts do not cut a transition short,
so that ordinary updates do not spoil it:

- a playing `Spin` of the same show, without `seek`, during `Landing` or `Closing`;
- `Ambient` during `Opening`;
- `Travel` during `RandomTrip` of the same show;
- `Landing` itself, which waits for 24 frames of `Travel`.

The first three replace what follows the transition. The last waits.

A scene is made once and kept while it is shown. The first frame, which is slow for `trails`, is made before any
animation frame is due. For a melt to a new ambient scene, the scene and its first frame are made ahead on `ui-prebuild`.
The renderer takes the finished scene from the `warm` holder, once. Only if there is no holder does it make the scene
itself, as it did before. So no render frame pays for the first frame of a new scene at a melt.

### The hold bar

`hold(text)` fills the bar over 0.45 s and keeps it until `release()` or any new post. A progress update is a post,
so it ends the bar. The app must not post progress while a button is held.

Over a spinning record the bar and the spin box are both pushed. `hold()` while the box sleeps is dropped. `sleep()`
ends a bar.

Today's bar is 17 rows high. Over a screen of the paper look it is a strip of paper, 24 rows high.

### Sleep and wake

`sleep()` fades the light out over 0.6 s, then draws nothing. A post while the box sleeps is kept and not drawn.
`wake(request=None)` draws the newest request (the one given, else the one held, else the last), then fades the light
in over 0.3 s. A `wake()` with nothing to draw only fades in.

### Crossfade

When the kind of request changes and `knob=False`, three blends at 1/4, 2/4 and 3/4 come first, then the request
starts. A crossfade runs on posts only, never on a hand-over from one request to the next. It does not run for
`Landing`, `Opening`, `Closing`, `ShutDown` and `Collecting`, which have their own way in, nor after `wake()`, nor when there is no
earlier picture. The blends are not counted in the numbers or the slow-scene guard.

All screens of the paper look are one kind of request, so there is no crossfade between two of them. A change between
a screen of the paper look and one of today's fades by the rules above.

### Frame rate

Frame number is `floor(elapsed x 20)`. A late frame is skipped and never queued. For a request that was posted, the
clock starts after its `start()`, so a scene that takes 100 ms to warm costs the request none of its first frames.
There are three tiers: 20, 15 and 10 frames a second. The paper look has its own (below).

- Down to 15 when the average cost of a frame (draw plus push) is over 35 ms across 2 s. Down to 10 when it is over
  55 ms, also straight from 20.
- Up one tier after 5 s at or below 30 ms (15 to 20) or 50 ms (10 to 15).
- The window starts again after a change, a pause of over 0.5 s, sleep or a still picture.
- The tier belongs to the animation that is running. A new kind of animation starts at the tier it last held itself,
  else at 20, with an empty window. `Landing`, `Opening`, `Closing` and `ShutDown` (and the crossfade frames) run at the
  tier in force and add no samples, so a slow landing does not leave the spin at 15.

Each change logs one INFO line: `Frame rate now N a second (frames took N ms on average)`.

`on_slow_scene` fires once per scene shown when `Ambient` or `Travel` average under 12 pushed frames a second over 5 s.
It is off when `fps_cap` is under 12. In the paper look only the full-screen picture (`Ambient`) is watched, and only
once it has opened.

`stats()` returns the tier and, per animation name, `frames`, `fps`, `draw_avg_ms`, `draw_worst_ms`, `push_avg_ms`,
`push_worst_ms` and `tier`. The same values are logged at DEBUG when an animation ends.

**In the paper look** (GZ-D-050) the tiers are 30, 20, 15 and 10. The cost of a frame is the longer of draw and push,
because the two run side by side. Down when the average is over 31, 45 or 60 ms; up when it is at or under 26, 38 or
52 ms. The windows are the same 2 s and 5 s. The top is `paper_fps`; `fps_cap` does not count. A request never runs
faster than its own rate. Today's requests run at 20, so they stay at 20 frames a second here too. The screens of the
paper look run at 30 and move the tier, the landing, the opening and the closing too. Only the two messages of Shut
down and Restart leave it alone.

### What is pushed

The paper look always sends the whole picture. The rules below are about today's look. In the paper look they are
about what today's screens draw into the canvas; a picture of a paper screen is finished and goes as it is.

The first push always covers the whole picture. On a psychedelic panel one black block goes first. After that only
what changed is pushed.

- Changed rows: runs less than 4 rows apart are joined, narrowed to the changed columns and sent top to bottom. The
  first frame of every request is pushed this way. `ListMenu` and the list screens use it throughout.
- The spin box only (84, 0, 76, 66): `Spin`, the boot record and `ShutDown`.
- The whole screen: `Travel`, `Landing`, `RandomTrip`, crossfades, `Opening`, `Closing`, `Ambient` and live scenes.
- The 22x22 box: `Collecting`, while only the turning record moves; the whole panel when the band, the row, the count or the names change.
- `Dial`: the first frame pushes what changed. The other two push only the hot reel's box: (3, 17, 52, 36),
  (60, 17, 31, 36) or (96, 17, 61, 36).
- The hold bar: the bar, (0, 0, 160, 17).
- A pre-built frame (see "Pre-built transitions" below) is pushed as bytes already in panel order with
  `Display.push_rotated(panel, 0, 0, 160, 128)`. That skips the dither, the pack and the transposing copy. It is used
  only when no bar is up, the frame is not the first of its run and the push mode is not changed rows.

If a push fails, the whole picture is sent again, at most once a second. Only a whole picture that got through ends
that: boxes pushed after the failure do not. Until a whole picture has reached the panel, every push is a whole
picture and the light stays off, so a first picture that failed is never followed by boxes on a wrong panel.

### The panel

A `Display` has no lock. After `start()` only one thread may call it: `ui-renderer` in today's look, `ui-push` in the
paper look.

- Rotation 90 is the default; `upside_down=True` gives 270 (the demo's flag is `--flip`). The psychedelic offset is added by the driver, not by the renderer.
- The picture is dithered once, anchored to the screen. A region outside 160x128, or data of the wrong length, raises
  `ValueError` before anything is sent.
- If the driver has no block push, or it raises, the whole picture goes through `disp.image()`. That is logged once.
  `stock=True` starts there. `Display.path` is `block` or `image`.
- The light is a `PWMLED` on GPIO19, made at 0. `brightness` is 0.1 to 1.0 (default 0.65). A fade is 12 equal steps
  worked from the elapsed time; late steps are skipped and the last value is exact. The light fades in over 0.4 s after
  the first frame, so the panel never shows garbage. Without PWM a plain `LED` is used, then no light.
  `Display.light_kind` is `pwm`, `on/off` or `none`.
- `screen_flags()` reads `~/.screen_desc`. `psychedelic_row` is true when a line holds that word and `true`, in any
  case. `bgr` is true when a line starts with `bgr` and holds `true`. Anything else, an error included, is false. The
  classic screen takes both values from it too.

### Errors

A drawing error logs a traceback once for that request and calls `on_error`. The request is dropped, with no retry, and
what follows it is shown. The last good picture and the light stay. A picture that cannot be made when a post, a
release or the hold bar needs it is handled the same way, and a `sleep()` or `wake()` of that round still happens.

If nothing was ever drawn, the notice `Screen trouble` is pushed and the light comes on. If that fails too, a dark grey
frame is pushed. An error anywhere else in a round is logged and the thread goes on after 1 s.

### Shutting down

`ShutDown()` shows 40 frames of the boot screen with the title `SEE YOU SOON`, the status `Shutting down` and the
line `Unplug when it goes dark`. The record slows by 0.92 a frame. Then the light fades out over 0.6 s and the panel is
dark.

A post during it takes over like any other. Once the panel is dark, a post is kept for `wake()`. A `wake()` alone shows
the shutdown again. A shutdown that cannot be drawn still ends dark.

### Trying it on the box

`tools/ui_demo.py` shows the whole tour on the panel through a real `Renderer`. It takes about 31 s. Stop the program
first, because it holds the panel, and start it again afterwards:

```
cd ~/gizzstream
sudo systemctl stop timemachine
~/tm-env/bin/python tools/ui_demo.py
sudo systemctl start timemachine
```

It needs the repo checkout, because it imports `test.ui_samples`. Flags:

- `--flip`: turn the picture around (rotation 270).
- `--rgb` or `--bgr`: set the colour order. Not both. Without either it reads `~/.screen_desc`.
- `--stock`: use the stock driver path, `disp.image()`.
- `--brightness B`: 0.1 to 1.0, default 0.65.
- `--no-panel`: run without a panel or any hardware library, for the timings of the machine you are on. The program
  need not be stopped for this.
- `--look now|paper`: which way of sending (default `now`). `paper` plays the same tour with two threads and adds the
  line `sending: two threads (ui-push)` to the block.
- `--live`: draw `Landing`, `Opening` and `Closing` frame by frame, as without pre-built bytes. By default the tour
  builds them all before the tour starts. The pasted block says which of the two ran.
- `--in-order`: build the frames during the tour, at the moments the app queues them (Landing at the settled Dial,
  Opening at the playing spin, Closing at the ambient scene). This shows what the builder costs the animations. Not
  with `--live`.

If the panel cannot be opened it prints `Could not open the panel: ...` and tells you to stop the program first, then
exits 1. Ctrl-C exits 130 and still prints the block. At the end the light fades out over 0.3 s and the pins are
released.

Per animation it prints a line such as `Landing: 19.0 fps, draw 8.4 ms (worst 20.7), push 0.9 ms (worst 1.4), wait
30.1 ms (worst 41.0), skipped 0, built 8/16, 20 fps tier, 16 frames`. `wait` is the idle from one push to the next
frame's start, `skipped` counts frames the tier dropped, and `built N/M` counts the frames pushed from bytes made ahead
out of those drawn. A later run of the same animation is labelled `Spin (2)`. After the line `--- paste this back ---` come a
header line (rotation, offset, colour order, push path, brightness and light) and the same lines again, with any
problems named. Device logs hold Plex login details, so paste only this block and never a log.

The `Opening` line is printed after the run, not at the beat that posts it. A pre-built `Opening` waits for the
spin to be at its angle (up to 36 frames) and then runs its 22 frames. The demo is read at the melt into the next
scene, 6.4 s after its post, which is later than the slowest run, at 10 frames a second (up to 5.9 s). Read at its own
beat (1.2 s) it would show only a few frames.

Frame rates the demo prints on a Mac are not the renderer's speed. A Mac wakes a sleeping timer late, so the demo
shows 5 to 12 frames a second there. With a polling wait, on one Mac, the real thread ran 20.0 frames a second in
`Spin`, `Opening`, `Ambient`, `Closing` and `Travel`, and 17.3 in `Landing`, which has one 65 ms draw. These are Mac
numbers. The box's numbers come from the checks on the box.

### Checks on the box

The owner checks these on the Pi before the renderer is used:

- The demo tour: right colours, smooth motion, even spacing, no garbage at the start, clean fades. Compare
  `--brightness 0.5` with `0.65`. Paste the block back.
- No tearing.
- The classic screen still works after `git checkout` back to `stable`.
- Over SSH, the sudo rule (see `Trixie Setup.md`, "The password-free rule"): install it once, then
  `sudo -k; sudo -n -l` lists the five lines without asking for a password.
- After a reboot with no SSH or sudo: Menu > Update code says `Up to date` or updates, never `Update failed`; Menu >
  Restart restarts by itself; Menu > Shutdown turns the box off.

## The app

Both looks run in this app. `app.py` is the program for `UI: gizz`. `states.py` holds its screens as one pure
`Controller`: no thread, no sleep, no clock of its own, and nothing imported from outside `timemachine.ui`. A test
drives it with a fake clock and a fake renderer. The menus are in "The menus" below.

### Choosing the screen

- `"UI": "gizz"` in `~/.timemachine_options.txt`, or no `UI` key, starts `timemachine.ui.app`. `"classic"` runs
  `livemusic` as before and stays classic, as a choice. Anything else, a capital letter included, logs a warning and
  runs classic. `UI` is read only when `MODULE` is `livemusic`.
- `tools/ui_switch.py gizz` and `tools/ui_switch.py classic` set the key and restart the service. `--no-restart` only
  writes the key. The tool keeps every other key and prints only the old and new value of `UI`, because the file can
  hold Plex logins. The restart is `sudo -n systemctl restart --no-block timemachine.service`, the one command the
  sudo rule allows. If it is refused, the key stays written and the tool says to run `install_service.sh`.
- The app builds the board with no classic screen and no backlight LED, so only `display.py` owns the panel and GPIO19.
  It never sets the classic `when_held` or `when_rotated`; `GpioInput` is the only input. The controls are wired once
  the archive has loaded, so pressing them on the first three screens does nothing.

### The screens

The controller posts one request to the renderer for each screen change. An event carries the token of the screen it
was made on (the state name and a number that grows on each screen change, not on a progress post). An event whose
token is old is dropped.

| State | Shows | Goes on to |
| --- | --- | --- |
| Boot | `Boot`: Connecting to Wi-Fi; after 60 s Still looking for Wi-Fi | Loading, once the box has an address; Setup if none comes (about 90 s) |
| Loading | `Boot`: Loading shows | Collecting when a download starts, else the Dial; with a saved date that has a show, it stays until that date's facts are read or 3 s pass |
| Collecting | `Collecting`: the collections in a row of records, one turning, with the count read. Up to 8 bands all show; from 9 a window of 7 slides along, the bands out of view counted by `+N` at the left and right of "First time only" (S03b, S03c). Steps not yet shown are dropped when the Dial opens | the Dial, when the saved date's facts are read or after 3 s (see the Dial note below) |
| Dial | `Dial`: the reels, venue, year bars or the now-playing footer | Travel (Select), Bands (Select on a date with two or more bands), Tapes, Random, Sleep, a notice |
| Bands | `Static` band list (S24): a row per band with its tape count, then BACK | Travel (a band row), or the Dial unchanged (BACK, Stop, Month, 30 s idle) |
| Travel | `Travel`, then `Landing` once the player reports playback | Playing; the Dial on a knob (the load goes on) or Stop (it is cancelled, see "While a show loads" below); Couldn't play after 60 s with no audio |
| Playing | `Spin`, with `seek` while FFwd or Rewind is held | Paused or Stopped, the Dial, Ambient, Sleep |
| Paused, Stopped, Ended | `Spin` with that state | Playing, the Dial, Sleep after 60 min |
| Tapes | `Static` tape list | Travel (choose), or back where it came from |
| Menu | The menu screens | see "The menus" |
| Random | `RandomTrip`, then as Travel | as Travel |
| Sleep | `renderer.sleep()` | the screen it left, on any control, which does nothing else |
| Ambient | `Opening`, then `Ambient`; `Closing` to leave | Playing, the Dial on a date knob |
| Setup | `Static`: the join QR (S21a/S21c) alternating every 6 s with the network name (S21b); then S21d-S21j as the setup goes | the Dial (menu origin) or Loading (boot origin) |
| Notices | `Static` with `screens.notice`, in amber | see below |

- The Dial: the venue shows 250 ms after the last detent. At startup the Dial waits for the saved date's facts for up to
  3 s; with a late read it redraws (same hot part, no roll) and replaces `Venue unknown`. With more than one band
  loaded, the year footer is the same for every date: the span of all bands, a bar per year counting shows, dimmed
  neutral bars, the current year amber. A date with shows by two or more bands reads `N BANDS` top right in place of
  `N TAPES`, and Select opens S24: one row per band (its name, `N TAPES` or `1 TAPE`), then BACK, with the highlight
  on the band the Dial shows. Select, Day or Year on a band row plays that band's best tape (if it is the show on the
  screen, see "While a show loads" below); BACK, Stop, Month or 30 s idle return to the Dial with the date unchanged. Hold Select
  still opens the tape list. A refresh during the startup wait can show `Venue unknown` until the venue is read again. The first-run hint shows until the first Select that starts a
  show (`seen_dial_hint`). Select on a date with no show blinks the date twice. A Year press shows `TODAY IN HISTORY`
  for 3 s; a second press on that date goes to the next year with a show. A Day press moves to the next show and does
  not play it. After 30 s idle with a show playing the Dial goes back to Playing and resets to the playing date. It
  does not go back while a chosen show loads: the Dial stays until that show plays or is given up at 60 s (GZ-D-065).
  Stop stops the player, cancels a show that loads and stays on the Dial (GZ-D-075).
- **Year knob (D-641).** One detent moves to the next year with a recording, not the next year of the list; the month
  lands on the first show at or after it, else the last. A turn with too few such years left stops at the last. From a
  year with no recording the next one in the direction turned is one step. At either end nothing moves, and the date
  and show stay. With more than one band the years are those of all bands together.
- **Years footer (GZ-D-044).** Drawn on the Dial when nothing plays; `screens._year_span` and `_year_marker`. Rows 110 to
  124 hold one bar per year; the amber triangle takes rows 105 to 107 (7, 5 and 3 px wide); rows 108 and 109 stay clear.
  - Span, one band: its years (`theme.year_range`; a last year of `None` reads as the latest year with a count),
    widened at either end only to a year with a recording on the box. With more than one band loaded: the first to the
    last year with a count. The span uses counts only, so it does not move while the Year knob turns.
  - Bars: 1 to 15 px high, in proportion to the year's shows; a year with shows is at least 1 px, and a year without
    shows is a 1 px `OFF` line. A bar is dimmed to 45% of the band's accent, or of the neutral color for several bands.
    There is a 2 px gap between bars up to 37 years; from 38 years the whole footer has none.
  - The chosen year is full amber, at least 3 px high, with the triangle centred on it (an even width rounds left).
    A chosen year outside the span draws no amber and no triangle.
- **While a show loads (GZ-D-074, GZ-D-075).** A is the show on the screen, B the one chosen after it.
  - Choosing A again (on the Dial, in the tape list, the band list, Favorites or This day) while it plays or is paused
    returns to it when nothing else loads. While B may be in the player, loading or cancelled, A is loaded again through
    Travel, from its first song, and B is dropped. If B failed before it reached the player, A plays on.
  - A is loaded again as the same tape: by its row when the date has more than one tape, and by its band when that band
    is not chosen, where the Dial stays. If its row is gone, the band's saved tape plays, else its best.
  - Stop on the Dial, Travel, Playing or Paused cancels B and stops A.
  - While B may be on its way to the player, also as tour mode's quiet load, Play/Pause does nothing.
  - After a load that may have reached the player is cancelled, replaced or fails, Play/Pause on the Dial, Playing,
    Paused, the tape list, a menu or Info loads A again, and FFwd and Rewind (tap and hold) send nothing, until a show
    plays. After a cancel, or such a failure (which also stops a playing or paused A), a speaker change stays silent
    (GZ-D-076). A load that replaced one on its way counts as such a failure when it fails.
  - B has 60 s from its start on the Dial and in Travel and, as a net, on Playing, Paused and the art.
- Play/Pause flips the screen at once. FFwd and Rewind taps move the shown track at once and add up. The player gets
  one `jump_to(track)` 0.6 s after the last tap, or when its worker is free. A burst that only ends on the last track
  sends nothing. While a jump runs, a burst is open, or less than 4 s has passed since the newest jump returned, the
  shown track comes only from the taps. After that, if the player's track differs from the newest target, the screen
  shows the player's. Held, FFwd seeks
  30 s ahead and Rewind 15 s back, on the hold and on each repeat. On Sonos a hold right after a skip waits at most 2 s
  for the room, then seeks within the track sent; a hold that passes a track end goes on to the next track. Each step
  that sends no seek logs one `sonos fseek: <outcome>` line. The player's position estimate does not see a pause made
  in the Sonos app.
- `OFFLINE` shows when a show is playing and its position has not moved for over 3 s. It is not judged while a
  player call is running, nor when the player gives no position. After a speaker change to the box's jack it is not
  judged until the jack's first sound, for at most 60 s from the end of the change (GZ-D-073). A change that fails and
  goes back to the jack gets the same wait, and one that succeeds clears a standing `OFFLINE`.
- Holds: Select with two or more tapes on the date goes to Tapes. Play goes to Random. Day puts the screen to sleep and
  leaves the audio alone. After 60 min with nothing playing the screen sleeps and, on the jack, the audio device is set
  to `null`, as classic does, unless it is already `null` or `pulse`. The labels exist only on the Dial, Playing and Paused or Stopped. Everywhere else every
  control acts at once. Stop and Month holds do nothing (GZ-D-014). YEAR has a hold on those screens only when the show
  there can be saved or removed (see "Favorites"); without one, a YEAR press acts when the knob goes down.
- While a hold bar is up nothing else is posted. The newest wanted screen is posted when the bar ends. A second
  control's hold is ignored while a bar is up. The seek display posts again after the hold fires.
- Ambient opens after `ambient_delay_s` with no input on Playing, with `visuals` on. In today's look a track change
  melts to a new scene with the caption, and so does every 3 min without one (for the paper look see "The paper look").
  Which scene is in "Which scene ambient shows next" below. Any control closes it and also acts; a date knob goes
  straight to the Dial. A pause, stop or end plays `Closing`, then the paused or stopped `Spin` 0.6 s later. A scene
  that runs under 12 frames a second (`on_slow_scene`) turns Ambient off until restart, in the paper look only at the
  third such scene. Other scenes are ignored.
- Notices:

| Notice | Text | Ends |
| --- | --- | --- |
| Sonos room not found | `SONOS` / Can't find the room / Playing on this box instead. | 4 s, or any control |
| Couldn't play | `COULDN'T PLAY` / the date / SELECT tries again · STOP goes back | Select retries; Stop goes to the Dial on that date; Month opens the menu (it returns to the Dial); a date knob goes to the Dial; other buttons do nothing. A show already playing keeps playing if the one that failed never reached the player and replaced no load on its way; else Play/Pause loads it again (see "While a show loads"). Sound that comes late for the show given up goes to Playing, as from the flight (GZ-D-070); after Stop, Month, a retry or another choice it changes nothing. A date knob gives the show up: its 60 s have run out, so it is cancelled at once on the Dial and later sound changes nothing. Only sound already reported when the knob turns still counts: it plays on the Dial, which goes back to Playing after its 30 s |
| No Wi-Fi | `NO WI-FI` / Can't reach the archive / Music resumes on its own | when a retry (every 10 s) works; any control closes it |
| Rolled back | `UPDATE` / Rolled back / The last update was undone. | 5 s, or any control |
| Favorite | `FAVORITES` / Favorite added, or Couldn't add it (see "Favorites") | 2 s, or any control |

Any other control closes a notice and does nothing else.

### Which scene ambient shows next

This is today's look. For the paper look see "The full-screen art".

`scenes.next_scene` picks the name. The first rule that fits wins:

1. The first scene after the Opening is the show's home scene.
2. The last track of a show of more than one track, in its first 3 minutes, goes home.
3. In the first 3 minutes of a track, a cue word in the title picks its scene. The owner's `cues` come first, then
   `scenes.CUES`. A word counts only whole.
4. From 9 minutes into a track, the 3-minute melts take the next scene of the band's deep list (`scenes.BAND_DEEP`, else
   `scenes.DEEP`).
5. Otherwise, the next name on the show's list.

How long the track has run is 0 at a track change, because on the jack the position read in that moment can still be the
old track's. At a 3-minute step it is the position read, carried forward, but only while the show plays, the position is
known and the box is online. Otherwise it is 0, so a guess never reaches the deep list.

A melt every 3 minutes never goes to the scene already on screen. `scenes.other_scene` takes the next different name on
the list instead. This counts the home scene at the start. If the list has no other name, there is no melt and the
scene runs on. A track change may pick the scene on screen: it melts to the same scene with the new track's seed.

The controller does not wait for the new scene. It asks `ui-prebuild` to make it, keeps showing the scene on screen, and
posts the melt when the scene is ready and at least 1.0 s has passed since the last melt, so no melt is cut short. A
newer step cancels an older one still being made. The caption starts with the melt, which can come up to about a second
after the track change. If the scene cannot be made, the scene on screen stays and the next step tries again. Any change
of screen (a menu, sleep, closing) cancels the one being made. Coming back from a menu or sleep is a cut to the scene
that was on screen.

### Players

With a saved Sonos room, `ui-player` waits for the network, then looks for the room 3 times (about 10 s each) before it
falls back to the box's jack and the `SONOS` notice. With no saved room it starts on the jack at once.

Both players have `jump_to(index)`: track `index` from 0:00, clamped to the show. The new screen's jack jump is done
by `PlayerAdapter.jump_to`: it sets mpv's `playlist-pos` and returns, with no 5 s wait and no seek; a jump to the track
playing seeks to 0:00. A paused box stays paused by design; the real player's behaviour there is not verified yet.
`GDPlayer.jump_to` is left to classic. `SonosPlayer` also keeps a skip trust
window and a network-free `progress()`, which `PlayerAdapter` reads for the position. See `docs/ARCHITECTURE.md`
(Players). The classic screen gets the trust window too, because `sonos.py` is shared.

The screen's track list is the player's own (`titles_of(adapter.player)`), after a load and after a speaker switch. On
Sonos that is the queued tracks, so a set break the room never gets is not counted and the track number, title, show
end, tour mode and song-cue scenes follow the room. The jack's list is the full one.

### Threads

All are daemons and named. The `ui-app` thread never waits for the network, the player, a file or `archive_lock`. A
handler returns in a few milliseconds even when the player is stuck.

| Thread | Does |
| --- | --- |
| `ui-app` | Reads the input queue (50 ms timeout) and the inbox of the workers, runs `Controller.handle` and `step`, posts to the renderer. In the paper look a post also goes through `paper.Front`, which queues a message for the scene. An error logs one line and calls `os._exit(1)`, so systemd restarts the program. The main thread waits on it |
| `ui-player` | Runs every player call in order, reads the position every 1 s when idle, and does the archive reads under `archive_lock`. The menus add `switch`, `artist`, `halt` and `power` |
| `ui-menu` | The menus' slow work, in its own queue: speaker discovery, the Info reads, the update check, the Visuals save |
| `ui-loader` | Waits for an address, loads the archive with a progress callback, builds the Dial snapshot and the date model, wires the knobs and input, starts the updater and the refresh, then ends |
| `ui-refresh` | Once after the archive loads: refreshes the downloaded show lists in the background and swaps them in while no show plays, then ends. A failure is logged and the old lists stay |
| `ui-renderer` | The renderer. `on_slow_scene` only puts a message in the inbox. In the paper look it takes the scene's messages and draws, and does not touch the panel; `on_slow_scene` there leaves the scene out first, and puts the message only at the third |
| `ui-push` | Paper look only: sends the pictures to the panel and works the light |
| `ui-prebuild` | Builds the pre-built frames, one at a time, and makes and warms the next ambient scene and the band's art pack (`ArtWarm`). In the paper look it does none of that: it makes the paper look's stage, Dial, art scenes and postmark ahead |
| `wifi-setup`, `wifi-web` | The Wi-Fi setup machine (menu start; at boot it runs on `ui-loader`) and the phone page's server. They post `("wifi", ...)` messages and never draw; see "The phone page: adding a page" |
| `ui-input-tick` | The input model's timer |
| `fav-copier`, `fav-probe`, `fav-server`, `fav-server-request` | Favorites: the copy, the check of archive.org, and the file server for a room; see `docs/ARCHITECTURE.md` |

The updater gets `archive_lock` (wrapped in `OwnedLock`, so its release after a timed-out acquire leaves another
thread's hold alone) and no screen. New shows reach the Dial when the update ends. While an update runs, Select, Stop and
skips wait for it.

### Pre-built transitions

This is today's look only; the paper look builds none of it.

These frames are built ahead, as panel bytes: `Landing` 4 to 15, `Opening` 0 to 21 and `Closing` 3 to 11. `Landing`
0 to 3 and `Closing` 0 to 2 blend the panel's last picture, so they are drawn live. Every pushed frame equals the live
frame byte for byte.

- A record or scene frame holds no text, so its key is the show (and, for `Opening`, the angle). A text frame also
  carries a key of the facts it draws (venue, cleaned title, track, count, tags, room, offline). If that key differs
  when the frame is used, or no view is given, the frame is drawn live. The progress-bar rows are patched at use from
  the current progress. `Opening` 14 to 21 use a scene the builder makes and warms for itself.
- `Landing` record frames are queued when the Dial settles on a date with a show (a new settled date drops the old
  ones), and at Select at the latest; its text frames when the tape is picked. `Opening` is queued when Playing starts
  (not when Visuals are off), its text frames `OPEN_AHEAD` (3 s) before Ambient. `Closing` is queued when Ambient opens
  and again on a track change. Only the controller knows those moments: it asks the app for the frames of the
  transition (`pre_for`, `pre_ahead`). One holder per kind, about 2 MB in all. A new show cancels the builds of the
  show before it.
- `Builder` makes one frame per step on `ui-prebuild`, yields 5 ms between frames and lowers its own priority where the
  system allows it. Bytes are the same as `Display.pack_panel(frame)` of the live frame. A step that fails is logged by
  type and its frames are drawn live.
- `Opening` waits, at most 35 frames, until the spin is at the angle it was built for. A missing frame, a frame the
  tier skipped or an angle that does not match is drawn live.
- `tools/ui_demo.py` builds first, as the app does. `--live` draws every frame; `--in-order` builds at the app's
  moments.
- The next ambient scene is built here too, as a `SceneWarm` holder: `Builder` makes the scene and its first frame in one
  step, which is the slow part. The builder thread owns the scene until it marks the holder finished. After that only
  the renderer touches it, and it takes the scene once (`take()`). A holder that is cancelled keeps no scene, whether
  that happens before, during or after its build. The controller asks for one when a step is wanted (`warm_for`, which
  is `App.warm_scene`) and only polls it. A scene that fails to build is logged by type, as any step is.
- The band's art pack is warmed here too. `App._warm` (when a show is chosen) queues an `ArtWarm`, and `SceneWarm.build`
  warms the pack after it has made the scene. A warm that fails never loses the scene: it logs one line and the scene
  runs with no overlay. See "Art packs".

### Settings

Both looks read this file. `~/.gizzstream/ui.json` is one JSON object. A missing or broken file means the defaults and
one log line. A key of the wrong type gets its default.

| Key | Default | Meaning |
| --- | --- | --- |
| `visuals` | `true` | Ambient on or off |
| `tour` | `false` | Tour mode: when a show ends, the next show of the band plays |
| `ambient_delay_s` | `45` | Idle seconds on Playing before Ambient |
| `fps_cap` | `20` | Highest frame rate of the earlier look, 1 to 20. The paper look does not read it |
| `look` | `"paper"` | Only exactly `"now"` chooses the earlier look (see "The earlier look") |
| `paper_fps` | `30` | Highest frame rate of the paper look, 1 to 30 |
| `seen_dial_hint` | `false` | Set to `true` after the first Select that starts a show |
| `brightness` | `0.65` | The backlight, 0.1 to 1.0 |
| `art` | `true` | The band's stencil and parade over ambient scenes, and Band art in the paper look; `false` turns them off (see "Art packs") |
| `bands` | `{}` | Band overrides, as in "Overrides" |

Each `bands` entry is checked before it reaches drawing code: a known collection, `accent` and palette colors as three
whole numbers from 0 to 255, four palette colors, scene names of either look (see "Overrides"), `years` as two whole
numbers, `eras` as 1 to 32 rows of a year and four colors, `cues` as 1 to 64 rows of words and a scene name, and `gel`
as seven colors. A bad field (one bad row of `eras` or `cues` drops that whole field) is dropped with one log line and
the rest of the entry stays. The app saves with a temp file and `os.replace`, and the
file keeps what was written in it: unknown keys, a bad band entry and a wrong-typed value stay as they were, and only
a key the app changed (`seen_dial_hint`, `visuals`) is rewritten. The app never writes `art` into a file that has no
`art` line, nor into a new or broken file; it keeps the owner's line as written. A broken file (not JSON, or not an object) is renamed to
`ui.json.broken` by the first save, which replaces an older `.broken`, and then the defaults are written. A file that
exists but cannot be read (for example, no permission) is left as it is: the save is skipped and logged, and the
defaults run until it can be read.

`look` and `paper_fps` belong to you and to `tools/ui_look.py`. The app never changes them: a save takes their lines
from the file as it is then, so a change made while the app runs stays. A `look` that is not `"paper"` or `"now"` gets
the paper look and one log line: `ui.json: look is not "paper" or "now"; using the paper look`. A `paper_fps` outside
1 to 30 gets the default and one log line.

The app reads the file once at start, so restart after an edit.

### Updating a gizz box over SSH

Menu > Update on the box does the same thing; the Stop hold does nothing. Over SSH, use the same two commands as for
classic (`docs/Trixie Setup.md`, "Updates"): `~/tm-env/bin/gizzstream-update --check`, then
`sudo systemctl start gizzstream-update`. After a good update the program restarts and the screen stays `gizz`. If the
new version fails to start, the box rolls back and shows `Rolled back` once.

## The paper look

"Paper Moon" is the look a box shows: a cut-paper stage with one lamp behind it. Its design is
`plans/paper-engine/design/SPEC-OVERHAUL.md`, whose rulings are `OV-1` to `OV-54`.

**Where it stands.** It is the default (GZ-D-055). The Dial, the flight to a show, the landing, Playing and the
full-screen art with its sixteen scenes are drawn in the paper look, and so are the lists, the questions, the messages
(with the boot screen and the words of Wi-Fi setup), Volume and Info, the Wi-Fi code and Collecting shows, and the two
screens for Shut down and Restart. The owner's checks on a real box, H1 to H4 in `plans/paper-release/`, are still to
do.

- `timemachine/ui/paper.py` decides what each post of the app shows. `timemachine/ui/paper_art.py` says which scenes
  the art may show. `timemachine/ui/papermoon/`, 29 modules, draws both. `gel`, `palette` and `eras` from `ui.json`
  choose its colors; `accent` is read and not used there (OV-16).
- At start, in the paper look, the app sets the interpreter's switch interval to 0.5 ms. After the archive has loaded
  it collects garbage once and freezes what lives (`push.freeze_memory`). The start tries the look first; see
  "Switching it on".

### Who does what

- **`Front`** (on `ui-app`) stands where the app's renderer was. It turns the posts in the table below into a
  `Screen` request and queues a message for each. Every other request goes on to the renderer unchanged. `App` builds
  it only in the paper look, and gives it no pre-built frames to ask for.
- **The queue.** The renderer keeps only the newest request. The queue keeps every message, so no knob turn and no
  landing is lost: 30 Dial posts in one round are 30 turns. A request of today's look, or sleep, empties it and tells
  the scene to forget what is on. While the box sleeps only the newest message is kept.
- **`Scene`** (on `ui-renderer`) is what is on screen. A `Screen`'s run takes the messages, draws, and returns the
  picture as finished 16-bit pixels. The two threads share the queue and one reference, the stage on show.
- **Jobs** (on `ui-prebuild`) make the slow things. The renderer looks whether one is finished and never waits.

| Request | Message | What follows by itself |
| --- | --- | --- |
| `Dial` | dial | |
| `Travel`, `RandomTrip` | flight | |
| `Landing` | landing | `Spin` |
| `Spin` | playing | |
| `Opening`, `Ambient` | art | `Ambient` after `Opening` |
| `Closing` | closing | `Spin` |
| `ListMenu` | list | |
| `Boot` | message | |
| `ShutDown` | message | |
| `Collecting` | collecting | |
| `Static` whose `data` is a list or a question | list | |
| `Static` whose `data` is a message, Volume, Info or the Wi-Fi code | message, volume, info, code | |
| `Static` with `about` set, after one of the screens above the lists | saving | |
| any other | none: the renderer gets it as it is | as it is |

**What a request says.** A paper screen cannot read back what a `draw` function writes, so each list and message
request carries a second field, `data`: a `ListData` (the level, its `Row`s of plain values, the chosen row, a question
and its note) or a `Said` (the kind of message and the names it needs). The controller fills it only in the paper look.
It is left out when two requests are compared, and today's look draws from `draw` as before. `Spin`, `Landing`,
`Opening` and `Ambient` carry a field `data` too: the choice of scenes, an `anim.Art` (see "The full-screen art"). It is
`None` in today's look and while the art is off.

**Covers.** A list, a question, a message, Volume, Info, the Wi-Fi code and Collecting shows lie over the screen that
is on. That screen is kept and comes back when it is posted again:

- A flight whose sound started under the cover lands.
- An art scene comes back open, without its record.
- Another show than the kept one comes on as on a fresh screen.
- The Dial comes back when it was the Dial underneath. From any other kept screen it is drawn anew.
- The kept screen is let go when it cannot come back: starting, looking for Wi-Fi, loading, a change of band, "This
  show didn't load" and Collecting shows.

A cover wears the colors of the last screen drawn. The box's own messages (starting, loading, Shut down and others) use
the home colors, and a change of band uses the new band's.

**Messages, Volume, Info.** In a message the moon says what happens: fallen (still after 6.25 s), up, or at work with
the bus on its way. A new status under the same title goes on where the old one had got to. The words are
`paper_lists.SAYS`.

**Shut down and Restart** are messages whose moon sets in 2.0 s. Then the light goes out, as after today's
`ShutDown`. The power-off and the reboot wait as in today's look, and the reboot still waits until its own picture is
on the panel. A refusal brings the light back with its message.

**The Wi-Fi code and Collecting shows** lie over the screen too, and the renderer cuts to them without a crossfade. The
code is the matrix as it is, on a white card at 3 px a square (up to 33 squares); no hold bar is laid over it. It takes
turns with its words every 6 s. Collecting shows has a moon for each band to load. One more is lit at most every
0.15 s, never past the band the loader has reached, and no screen is kept under it.

**Names.** A paper screen keeps the name of the request it came from (GZ-D-052), so the healthy-start mark, the
slow-scene guard and `stats()` work as before. The guard is told of one scene at a time (see "The full-screen art").

The scene reads the clock itself and does not count frames, so a slow box shows fewer pictures of the same move. A
picture that will not change any more ends its run, and nothing is drawn or sent until the next post.

### When a picture cannot be made

- **A list or a question.** Today's picture of it is shown instead, so a menu can always be used. The log has one line,
  `paper: list <level> failed, today's picture is shown`, with the traceback. While that list is open, its later posts
  stay in today's picture. The screen under it is kept, and a list of another level is tried in the paper look.
- **A message, Volume, Info, the Wi-Fi code or Collecting shows.** The request is dropped as any request that cannot be
  drawn (see "Errors"): the last picture stays, and the next post starts afresh.
- **Anything else** forgets what is on in the same way.
- **`Screen trouble`** is today's plain notice in both looks.

### Adding a list, a message or a row

- **A row of the menu:** `menus.py` (`PAPER_MENU` for the order and the level, `paper_rows` for the value, `MAIN` and
  `main_rows` for today's look) and the `Controller` method `_row_<action>`.
- **A list:** a function in `menus.py` that returns its `ListData`, passed as `data=self._data(...)` where the request
  is posted; a menu level also goes into `menus.LEVELS`, `_post_level` and `_level_data`.
- **A message:** its words in `paper_lists.SAYS`, and `data=self._data(lambda: Said(kind, names))` where `states.py`
  posts it. A notice from `states.NOTICES` also needs its entry in `SAID_NOTICES`.
- **A request class:** `paper.KINDS`, and its row in the table above. Until it is in `KINDS` it is drawn by today's
  code.

### The screens

- **Dial.** The date turns with the knobs. The venue shows at once when it is already known. A small moon shows when
  another show plays.
- **Flight and landing.** The street falls away from the Dial that was on. The landing starts when the sound is ready
  and the stage of the show is made, 5 s later at the latest. It hands over to Playing without a cut. If the show is
  paused, stopped, over or being sought, Playing comes on at once. From the 15th second of a flight with no sound, the
  line with the band's name says `Still loading`.
- **Playing.** Pause lowers the lamp, stop and the end put it out, and a sign says which. When nothing moves any more,
  nothing is drawn. A new stage (another show, speaker, "saved" or recording kind) is made aside; the old picture stays
  for 1 s at most.
- **Saving.** The notice and the hint come over Playing or the Dial, with the show's postmark. The postmark is cut
  ahead while YEAR is held. If it is not ready, the notice comes without it and the heart still appears.
- **The full-screen art** shows one scene at a time; see below. It opens out of the record and closes back into it.
  Playing stays on until a scene is made. With Visuals off no scene is made.
- **Hold bar.** A strip of paper over the picture, 24 rows high.

Made ahead on `ui-prebuild`: the stage during a flight, and a new stage for Playing; the Dial of the playing show and
then the scene the art would open with, after 1.2 s of Playing; the next song's scene while the art is on; the postmark
while YEAR is held. Nothing is made at load.

### The full-screen art

**The scenes** are `program.SCENES`, sixteen: Paper rose, Band art, Tie-dye, Poured paint, Light-show dish, The drive,
Paper sea, The works, Feathers, Oscilloscope, Paper tunnel, Kaleidoscope, Poster rays, Donuts, Scales and Bouncing
icon. The controller's own scene names are ignored in this look.

**Who chooses.** `paper_art.Chooser`, which the app hands to the controller (`art_for`) in the paper look only. It asks
`program.py`:

- The order of a show's scenes comes from the band's list (the owner's `scenes`, when set). One of the first two is
  first, and the show's seed deals the rest. It is dealt once, at the show's first choice, and kept.
- A cue word in the song's title picks its scene, the owner's `cues` first. A cue word with no `a-z` or digit is
  ignored. From 9 minutes into a song the band's deep list takes over. The same scene never comes twice in a row.
  A cue counts in a song's first three minutes only, and in them the last song of a show with more than one song takes
  the first scene of the order, whatever it is called.
- With `art` `false`, Band art is left out, from the order and from the cues.

A choice (`anim.Art`) holds names in order of preference, spare names (the band's own list, for when the owner's are all
out) and the names for the next song. It travels in the `data` of the request.

**When.** A new song, each 3 minutes played in one song, and each opening. A seek, and a time when the position is not
known, make no step; the next 3-minute mark that is played through does. Coming back from a menu is not an opening.

**Making and changing.** A scene is made on `ui-prebuild`, one at a time, behind what a control needs: a stage and a
postmark come first. In Playing a changed wish waits 1.2 s, so quick skipping makes nothing for the songs passed over.
The shown scene and at most two more are kept; another show lets them all go. Until a scene is ready the present one
stays. When it is, the record opens from the middle of the screen onto it, both pictures still. The song's name rises
when the song changes, at once, and not at a 3-minute step. A scene that cannot be made or drawn is passed over for the
rest of the show, with one log line.

**The guard.** A scene that runs under 12 pictures a second is left out for every show until the next start. It stays on
until the next one is made. The third turns the art off, as in today's look. Each one writes one log line, such as
`paper: sea left out, 9.8 a second`.

**The drive** takes its stops from this show and the band's next seven dates. A date with no known venue is left out.
The venues are read one at a time, when the player has nothing else to do and a show plays. A drive does not change once
it is made.

### The line in the log

While the picture moves, the paper look logs one line a minute:

```text
paper: Ambient 29.9 a second, 3 late, slowest 48 ms
```

- `Ambient` is the name of the screen on when the line is written.
- `29.9 a second` is the pictures of that minute over its length.
- `3 late` counts the picture numbers passed over. At a lower tier, and with `--fps 20`, the pictures left out by
  design count too, so read the rate.
- `slowest 48 ms` is the longest time between two pictures.

A still picture, sleep or a screen of today's look ends the count with no line.

To watch a box, run this on it until Ctrl+C. It prints the line, the temperature and the program's memory once a
minute. Put `sudo` before `journalctl` if no line comes after two minutes of motion.

```text
while sleep 60; do journalctl -u timemachine --since=-70s -o cat --no-pager | grep ' paper: ' | tail -n 1; vcgencmd measure_temp; grep VmRSS /proc/$(systemctl show -p MainPID --value timemachine)/status; done
```

### Switching it on

A box shows the paper look by itself. Run the tool on the box to change that. It works on `~/.gizzstream/ui.json`,
keeps every other key, and restarts the program:

```text
~/tm-env/bin/python tools/ui_look.py now
~/tm-env/bin/python tools/ui_look.py paper
~/tm-env/bin/python tools/ui_look.py paper --fps 20
```

`now` writes `"look": "now"` and removes `paper_fps`. `paper` removes `look`, and writes `paper_fps` with `--fps`. With
no file and no `--fps`, `paper` makes none. `--no-restart` only writes the file. It prints `look: old -> new`, where
`old` is the look the file gave before. It exits 0 when done, 1 when the file is written but the restart was refused (run
`install_service.sh`), and 2 when nothing was written.

**The trial at start (GZ-D-067).** Before the panel is touched, the app loads the paper look and draws one Dial with it
(`paper.trial`). If that raises, this run shows the earlier look and the log has one line,
`paper: cannot start, today's look instead: <error type>`. `ui.json` is not changed, so the next start tries again.

### Tools for the drawing code

In `tools/papermoon/`:

- `render.py` draws every screen and every strip. `--out DIR` chooses a folder, `--compare` compares with
  `test/reference/papermoon` (only the pictures that are there, and it says how many it skipped), `--sheet DIR` makes
  contact sheets.
  **Without `--out` or `--compare` it writes into `test/reference/papermoon`, all 56 strips included, though only 12
  of them are committed.**
- `check.py` checks the words and the finished pictures of a show: `states`, `bands` or `shows`.
- `soak.py` looks for crashes and for pictures that are not the same twice.
- `bench.py` times drawing and sending on the machine it runs on. On the box, stop the program first.

### What was decided

- **GZ-D-047.** Paper Moon is the new look, and `OV-1` to `OV-54` are adopted. Code and docs cite them as `OV-n`.
  Where they differ from an earlier decision, the earlier one holds for today's look and the ruling holds for the paper
  look (`plans/paper-engine/design/KEEP-CHANGE-DROP.md`, "Your rulings").
- **GZ-D-048.** The switch is `look` in `ui.json`, `now` (the default until GZ-D-055) or `paper`, read at start.
  `tools/ui_look.py` writes it.
- **GZ-D-049.** The second thread, `ui-push`, runs only with `look` `paper`. The design's build order had it for both;
  today's look keeps its one thread.
- **GZ-D-050.** The paper look has its own highest rate, `paper_fps`, and `fps_cap` does not touch it. This replaces
  the `fps_cap` part of OV-47, because the app has written `"fps_cap": 20` into most files.
- **GZ-D-051.** OV-49 is corrected: the switch interval is set in `app.main`, before the loader starts, and the memory
  is collected and frozen once, after the first load, on `ui-loader` and not on the threads that draw, send or take
  input.
- **GZ-D-052.** The names stay. The paper look's runs count under today's names (`Dial`, `Travel`, `RandomTrip`,
  `Landing`, `Spin`, `Opening`, `Ambient`, `Closing`), so the healthy-start mark, the slow-scene guard and `stats()`
  keep working.
- **GZ-D-057.** The paper look sits between the app and the renderer, as `paper.Front`, and the renderer is not
  taught the screens. A queue of messages goes beside the renderer's one request slot, because the slot keeps only the
  newest post and no turn or landing may be lost.
- **GZ-D-054.** `ui.json` takes the scene names of either look. Each look reads the names it has, and what the owner
  wrote is never rewritten.
- **GZ-D-062.** `papermoon.program` decides which scene, and the controller says when, with which song and second. One
  plain function, handed over by `app.py`, answers with names in order of preference. They travel as `data` on four
  requests; no request is added.
- **GZ-D-063.** Scenes are made on `ui-prebuild` behind what a control needs, and the shown scene and at most two more
  are kept.
- **GZ-D-064.** A scene too slow to draw is left out; the art goes off only at the third.
- **GZ-D-053.** The menu of the paper look has ten rows and a Settings level for the rows used least. Today's look keeps
  its fifteen rows. Both orders are data in `menus.py`.
- **GZ-D-058.** A request carries what it says as `data` beside `draw`. It is filled only in the paper look, so today's
  requests and pictures are what they were.
- **GZ-D-059.** The screen under a list or a message is kept, not made again, so closing a menu costs nothing. It is
  let go when it cannot come back.
- **GZ-D-060.** When the paper picture of a list or a question fails, today's picture is shown, so a fault in the
  drawing never leaves the box without a menu.
- **GZ-D-061.** In the paper look Restart goes dark as Shut down does: the moon sets and the light goes out. The reboot
  waits as before.
- **GZ-D-055.** A box shows the paper look. `"look": "now"` in `ui.json` brings the earlier look back.
- **GZ-D-065.** A chosen show has 60 s to start, because archive.org can be slow to begin a song. The flight says
  `Still loading` from its 15th second, and the Dial does not go back to Playing while that show loads.
- **GZ-D-066.** A switch from a room to the jack keeps the song and the place in it.
- **GZ-D-067.** The app tries the paper look at start. If it cannot draw, that run shows the earlier look.
- **GZ-D-068.** The phone page takes the fixed colors of the paper look. Every text on it stands 4.5 to 1 or more
  against what is behind it.
- **GZ-D-069.** The C library's memory pools are limited to two, the first thing the program does, for either screen and
  for classic. A limit the environment already sets wins.
- **GZ-D-070.** Sound that comes after "This show didn't load" goes to Playing, in either look. A show that was
  cancelled or replaced changes nothing.
- **GZ-D-071.** A speaker change while a show loads starts that show at its first song on the new speaker. If it never
  reached the player, the earlier show moves with its place. A show is shown as playing only once it has sound.
- **GZ-D-072.** mpv's stream cache on the box's jack is limited to 64 MiB ahead and 16 MiB behind.
- **GZ-D-073.** After a speaker change the box's jack counts as loading until its first sound, for at most 60 s. No
  stall is judged in that time.
- **GZ-D-074.** Choosing the show on the screen again while another loads loads it again, from its first song and as the
  same tape, and drops the other. If the other failed before it reached the player, the show plays on.
- **GZ-D-075.** Stop cancels a show that loads. Play/Pause does nothing while a load may be on its way to the player,
  and no command shows a late load as playing before it has sound. After the cancel of a load that may have reached the
  player, Play loads the show on the screen again from its first song.
- **GZ-D-076.** What was stopped stays stopped: a speaker change after that Stop moves the show silent.
- **GZ-D-077.** The FLAC badge follows the speaker after every change that succeeds. After one that fails it stays.
- **GZ-D-078.** With tour mode off, a show that ends by itself is marked ended on every screen, and the screen stays the
  one it is. This replaces RB3 of show-end, which left an end under the Dial, the tape list, a notice or sleep unmarked.

## The menus

`menus.py` holds the menu rows and the moves between them; `states.Controller` builds it and delegates. Like the
controller it is pure: no player, network, file or subprocess call. A row that needs one emits a command, and a worker
thread runs it (`ui-menu` for slow reads, `ui-player` for anything that touches the player). The result comes back as an
inbox message. Month on the Dial, Playing, Paused or Ambient opens the main menu on its first row; from
Ambient it is a cut. On the tape list Month closes the list. On the boot screens, Travel, notices and confirms Month does what it did before, and Sleep only
wakes. GZ-D-026 keeps the Update row here, which overrides GZ-D-014 for that one row.

The two looks order the rows differently (GZ-D-053). Today's look has one main menu, `menu` in the table below. The
paper look has these two levels; a box without favorites has no Favorites row in either look:

- `menu`: Random show, This day, Favorites, Artist, Tapes, Speaker, Volume, Tour mode, Settings, Back
- `settings`: Visuals, Wi-Fi, Info, Update, Restart, Shut down, Back

What a row does, when it is muted and every timer are the same in both. In the paper look Settings opens from its row;
Month or Back there goes up to the main menu on the Settings row, Stop or 30 s with no input closes, and Info, Update,
the Wi-Fi question, a restart or shut down that was canceled or refused all lead back to Settings. Visuals flips and
stays there. So where the table and the notes below lead from Info, Update, Wi-Fi, Restart or Shut down to S10, read
Settings in the paper look.

| State | Screen | Opened by | Goes on to |
| --- | --- | --- | --- |
| `menu` | S10 main menu: ARTIST, SPEAKER, RANDOM SHOW, FAVORITES, THIS DAY, TOUR MODE, TAPES, VISUALS, VOLUME, INFO, WI-FI, UPDATE, RESTART, SHUT DOWN, BACK | Month | the rows below; Month or Stop closes |
| `settings` | Settings, the paper look only | SETTINGS on the main menu | the rows below; the main menu (Month, BACK), the origin (Stop, idle) |
| `thisday` | S22: the shows on today's month and day, oldest first, BACK last | THIS DAY | S10 (Month, idle), the origin (Stop), or Travel for a chosen show |
| `favorites` | S25: RANDOM FAVORITE, SAVE or REMOVE THIS SHOW, the favorites, BACK | FAVORITES | S10 (Month, idle), the origin (Stop), Travel for a chosen show, `confirm` for REMOVE |
| `volume` | S23: the level 0-100 and a bar | VOLUME | S10 (Select, Month, idle), the origin (Stop); the level is saved on any close |
| `artist` | S11 band list: ALL BANDS, the listed artists by name, BACK | ARTIST | the current band closes the menu; another switches |
| `switching` | S11c, the new band's record spinning | a band | the program restarts |
| `speaker` | S16: THIS BOX, the rooms, SEARCH AGAIN, BACK | SPEAKER | the current output closes the menu; another switches in place |
| `info` | S12: Wi-Fi, IP, Version, MAC | INFO | S10, on any control or after 60 s |
| `confirm` | S13 with CANCEL selected | RESTART, SHUT DOWN, WI-FI, a remove | S10 (cancel), `power`, or `setup`; a remove goes back to where it was asked |
| `setup` | S21a-S21k, see "The phone page: adding a page" | WI-FI, through its confirm (S13e); also entered at boot | the Dial after Stop, a join or a refusal; at boot, Loading |
| `update` | the boot layout, record spinning | UPDATE | S10, on any control once a final status shows |
| `power` | Restart or Shut down screen | a confirm | the box goes down; on a refusal a notice, then S10 |

- **Moving.** Any knob moves one row per detent, whatever the step count (on VOLUME it moves the level). The list stops at both ends. Muted and
  searching rows are skipped; the highlight stays when none is left that way. Select, or a Day or Year press, chooses
  on press-down. Month goes back one level and closes from S10. Stop closes from any level. 30 s with no input closes
  `menu`, `settings`, `artist`, `speaker`, `confirm`, `thisday`, `volume` and `favorites`, not Info, Update, a switch or a power screen. Closing redraws the screen the
  menu came from, as it is now. BACK is always last. Holds do nothing in a menu.
- **Music keeps playing.** Opening, moving in, going back and closing send no player command (except a VOLUME turn, which sets the jack's level). Play/Pause, FFwd and Rew
  act as on Playing and leave the menu open. On Info they only close it. After a cancelled load, Play/Pause in a menu
  or on Info loads the show again instead and goes to Travel (see "While a show loads"). A track that ends while a menu
  is open shows when the menu closes.
- **Rows.** RANDOM SHOW closes the menu and starts the random trip. TAPES opens the tape list with the Dial's date when
  opened from the Dial, else the playing show's date, and is muted with one tape or none; a tape from another band's row
  shows that band on Travel. VISUALS flips at once and saves `visuals` in `ui.json`, keeping its other keys: off means no
  Opening after the delay.
- **Back to the box's jack.** A switch from a room to the jack waits up to 30 s for the jack to open the file, then
  seeks to the old place (GZ-D-066). If the place cannot be set, the track starts at 0:00 and the log has one line.
- **Artist.** The menu opens on the current row. The rows are ALL BANDS, then every artist of the shipped list
  (`artists.json`) sorted by name, then BACK; a folder on the card that is not in the list is not shown. ALL BANDS is
  current when the chosen bands are all the listed ones, and picking it saves the list's ids. A chosen name outside the
  list still loads but has no row; the Artist value is its name when alone, else `N bands`. With no usable list the
  rows are the downloaded folders, as before. Choosing another band saves state, saves `COLLECTIONS`, stops the player and restarts the program. A `stop()`
  that raises still restarts.
- **Speaker.** Rooms appear as their names are read, with LOOKING dots (and SEARCH AGAIN hidden) while the search runs,
  or a muted NO SONOS FOUND. The highlight stays on its item as rows arrive. Switching runs on `ui-player`: stop the old
  player (an error is logged and never stops the switch, so a room that is off cannot block the move), get the new one,
  load the same tape at the same track and position (the track is mapped by title into the new player's list, which
  then becomes the screen's track list), keep the play state, save `SONOS_SPEAKER`, then `SPEAKER CHANGED`
  shows for 2 s. The box's own jack player is made once per process and reused. If the new output fails, the screen
  says `Couldn't switch` and `Still playing on` the old output, the old player carries on and nothing is saved.
  While a show is loading (GZ-D-071): once it is in the player, the new output starts it at its first track, 0:00,
  playing (silent if it was cancelled), and the screen shows it only once it has sound, with its own track list; the
  60 s count from the start of the load. A failed switch starts it again at 0:00 on the old output. If it never
  reached the player, the earlier show moves as above.
  On the jack `OFFLINE` waits for the first sound (GZ-D-073). The `FLAC` chip is that of the new output after a change
  that succeeds, and stays after one that fails (GZ-D-077). With another show in the player than on the screen, a change
  to a room keeps the chip until that show sounds, and a change to the jack clears it.
- **Info.** Each value reads on `ui-menu` and shows `...` until known: Wi-Fi name (or `Not connected`), IP, version
  as `gizzstream <tag> (<short commit>)`, and the MAC. A read that fails or takes over 5 s shows `unknown`.
- **Update.** The worker waits up to 10 s for an IP. With none, the screen says `No network` and the update unit is not
  started. Otherwise it follows `updater.follow_update` and shows each text. `offline` also reads `No network`;
  `Update failed` is for real failures and for a follow that ends with no answer. Music plays on. Controls do nothing
  during the check; the final status stays until any control, then S10. The updater's own restart ends the program as
  before.
- **Restart and Shut down.** CANCEL is selected first. Confirming saves state and stops the player, then Restart shows
  `Restarting` with no crossfade and runs `sudo -n reboot` 1 s later, once the renderer has reported that screen on
  the panel (5 s after the confirm at the latest, with a warning in the log), and Shut down plays `ShutDown` (the record
  slows and the light fades) and then runs `sudo -n poweroff`, both as argument lists with no shell. A refusal shows
  `Couldn't restart` or `Couldn't shut down` with the hint `Run install_service.sh once`, then S10; the player is left
  stopped at the first track.
- **Wi-Fi.** WI-FI asks "Set up Wi-Fi?" (S13e, CANCEL first). Confirming saves state, stops the player, and starts
  setup on its own thread (the music stops, unlike the other rows). It is refused with S21k while an Ethernet cable has
  an address. Stop on the code (S21b, S21c) or phone (S21d) screen of a menu start leaves setup and reconnects the saved network
  (S21i); a setup that began at boot has no Stop.
- **Saving.** `optionsfile.update_options` changes only the keys it is given, keeps every other key and its type, and
  writes a temp file, `fsync`, then `os.replace`. `adapters.save_state` writes the same way.

- **Tapes list (GZ-D-027).** Tapes rows name the recording kind and show 5 drawn stars with the review count. Chips are
  `SBD` or `MTX` by kind, and `FLAC` only when the Sonos room was sent FLAC. The box picks the first tape of a date by
  kind (soundboard and matrix first), then by a rating weighed against a fixed 3.5, so one lone high rating does not win.
- **This day, Tour mode, Volume (GZ-D-028).** S10 grows from 11 to 14 rows. THIS DAY (after RANDOM SHOW) reads
  `Dec 17: 3 shows` and is muted (`No shows on Dec 17`) when the date has none. It opens S22: one row per show on that
  month and day across the installed bands, oldest first. The row name is the band alone; the value is
  `<year> · <venue>` (a middle dot, U+00B7), or `<year> · ...` until the venue is known.
  Select plays that show through Travel; the show already playing just returns to Playing, or is loaded again while
  another loads (see "While a show loads"). TOUR MODE (after THIS DAY)
  flips at once and saves `tour` in `ui.json`: on, the next show of the same band plays when a show ends, through
  Travel from Playing, Paused or Ambient, and as a quiet load (the screen stays) from the Dial or a menu; Stop,
  a speaker or band change, Restart, Shut down, Wi-Fi setup or Update give a quiet load up. VOLUME (after VISUALS) opens
  S23, a number and a bar, 5 points per detent on any knob, and is muted when the output is a Sonos room (its volume
  is set in the Sonos app). The level is set live and saved as `VOLUME` in `etree_state.json` when S23 closes.
- **The end of a show on the jack (GZ-D-029).** mpv reports -1, not `None`, whenever it goes idle, so the app takes a
  -1 as the end only when the last track of a show that is Playing or Paused was the one playing and nothing is loading,
  jumping or switching. The screen then shows Ended (S07c), or Travel with Tour mode on, as on a Sonos room. Play
  after the end restarts the show from track 1; Rewind and FFwd do nothing. The jack waits at most 10 s for each start
  of sound; a slower load shows Playing only once sound starts and is given up at 60 s (GZ-D-065). The saved track
  after the end is `null`.
- **The end of a show on every screen (GZ-D-078).** With Tour mode off, jack and Sonos, both looks, a show that ends by
  itself is marked ended whatever screen is up, and the screen stays. On Playing, Paused and the art it is the Ended
  screen. The Dial shows no `now playing`, one Play starts the show again from track 1, and the Dial no longer goes back
  to Playing by itself. The tape list has no playing mark, also when it is opened after the end. After a notice, sleep or
  a list, the way back shows the end of the show.

The speaker switch, the skip rule and the pre-built frames are also described in `docs/ARCHITECTURE.md`.

## Favorites

Both looks have favorites. A favorite is a show you saved. The box keeps a copy of it, so it can still play when
archive.org cannot be reached.
The box still needs its network to start. A heart marks a favorite on the Dial and on the playing screen. The classic
screen has no favorites.

### Save and remove

- **Save.** Hold YEAR (`HOLD: SAVE SHOW`) on the Dial or on the Playing or Paused screen. The box says
  `Favorite added` and, below it, how the copy goes: `Copying it to this box.`, or for a stream-only show `Copying an
  audience tape for offline.`, `Copying another tape for offline.` or `This one streams only.` A save that fails says
  `Couldn't add it`. The notice stays 2 s, or until any control. The music is not touched.
- **Which tape.** The one playing or paused when it is that show, else the one Select would start.
- **Remove.** Hold YEAR on a favorite (`HOLD: REMOVE SHOW`), or use `REMOVE THIS SHOW` in the list, then confirm
  `Remove it?` (CANCEL first). The files are deleted at once, or, for the show loaded in the player, after another show
  is loaded.
- On those screens a YEAR press now acts when the knob is let go, because the knob has a hold there.
- Plex shows and shows stored on the box (`Local_*`) cannot be saved: there is no hold on them.

### The list

Menu > FAVORITES. Its second line reads `Hold YEAR to save a show`, `1 show` or `N shows`.

- `RANDOM FAVORITE` (with two or more saved): another favorite than the loaded one.
- `SAVE THIS SHOW` or `REMOVE THIS SHOW`: the show of the screen the menu was opened from.
- One row per favorite, newest first: the band, then the date and the venue, or how the copy stands: `Waiting to save`,
  `Saving N%`, `Card is full` or `Streams only`. Choosing the show already playing returns to it, or loads it again
  while another loads (see "While a show loads").
- `BACK`.

A favorite of a band that is not chosen plays too. The Dial stays where it was, the menu's TAPES row reads
`Not for this favorite`, and TOUR MODE does not go on from it.

A favorite plays the tape that was saved, even if the box would now pick another. Another row of the tape list (hold
Select) still plays that tape.

### The copy

- One show at a time, in the order saved, in the background. One file per track: MP3, or Ogg for a track with no MP3,
  never FLAC (GZ-D-045). Music plays on. A lost connection is tried again, after 5 s at first and at most every 10
  minutes. A copy cut by a restart goes on.
- **2 GB.** The box keeps 2 GB (2,000,000,000 bytes) free on the card. A show that would not leave that much reads
  `Card is full`. It is tried again after a removed show's files are deleted, and at the next start.
- **Stream-only shows.** archive.org lets some recordings (many Grateful Dead soundboards) be streamed, not
  downloaded. The box keeps to that: it never copies such a tape. It copies another tape of the same date, if there is
  one, and plays it only when archive.org cannot be reached and that copy is whole.

### Where it plays from

- **This box.** Every track already on the card plays from the card; the rest stream.
- **A Sonos room.** The room streams from archive.org as before. Only when the copy is whole and archive.org does not
  answer (within 5 s) does the box serve the files to the room over the home network. The addresses are random, are new
  at every start, and only the loaded show's files and those still held are served.

### The files on the card

Everything is in `~/.gizzstream/favorites/`: `index.json` (the list) and `shows/`, one folder per show. A broken list
is renamed `index.json.broken-1` (then 2, and so on) and a new one starts. An update never touches the folder, and the
box never deletes a folder the list does not name.

To clear all favorites, for example on a cloned card, stop the program first:

```sh
sudo systemctl stop timemachine.service
rm -r ~/.gizzstream/favorites
```

To free copies the list no longer names: save that tape again, then remove it. Or stop the program, list those folders
with their sizes, check them, then delete them:

```sh
cd ~/.gizzstream/favorites && test -f index.json && for d in shows/*; do grep -qF "\"${d#shows/}\"" index.json || du -sh "$d"; done
```

```sh
cd ~/.gizzstream/favorites && test -f index.json && for d in shows/*; do grep -qF "\"${d#shows/}\"" index.json || rm -r "$d"; done
```

With no `index.json` both do nothing. Start the program again with `sudo systemctl start timemachine.service`.

## The phone page: adding a page

The Wi-Fi setup hotspot serves small web pages from `timemachine/wifi/web/`. The box's own screen stays the main
control; a page exists only while setup runs. Plain HTML and inline CSS, no framework, no outside address, touch targets
of 44 px or more. Playback controls on a page are out of scope.

**Colors.** `layout.py` holds the fixed colors of the paper look, equal to what `papermoon` uses (the gel `canyon` and
the ink and amber of the letters); a test holds them equal. `BLACK` (12, 8, 30) is the ground, `INK` (255, 243, 222)
the text, `AMBER` (255, 190, 40) and `MUTE` (255, 198, 130) the accents and hints, `OFF` (40, 20, 76) the fields and
`FAINT` (172, 60, 72) the field borders. A new page keeps every text at 4.5 to 1 or more against what is behind it.

**Files to add.** One module `timemachine/wifi/web/<name>.py` with `register(router, machine)`, and its name in
`PAGES` in `timemachine/wifi/web/__init__.py`. Build the HTML with `layout.page(title, body_html)`. List the module
in `setup.py`'s `packages` only if it is a new folder.

**`register(router, machine)`.** Add handlers with `router.add(method, path, handler)`. A handler is
`handler(request, bound) -> Response`; `request` has `method`, `path`, `host` and `form`, and `bound` is the box's
address (`10.42.0.1`, with `:port` when not 80). Pass `any_host=True` only for a captive-portal probe path; every other
route answers only a Host that names the box, and anything unknown gets `302` to `http://<bound>/`. A form action is
the absolute `http://<bound>/<path>`, so it works on a probe page fetched under another Host.

**The seam.** A page asks the machine, never NetworkManager, and never imports `Setup`. Its methods:

| Method | Gives |
| --- | --- |
| `networks()` | the list found when setup began (or at the last retry): `Network(ssid, signal, security)`, strongest first |
| `status()` | `Status(state, network)`; `state` is `ready`, `joining` or `failed` |
| `seen()` | call on a page fetch; the first one of a session shows S21d |
| `join(ssid, password, hidden)` | `"ok"`, `"busy"` or `"invalid"`; the box takes the join at its next pass |

`test/wifi_fakes.py` has `FakeMachine` with the same four methods for page tests; a real `PageServer` on
`127.0.0.1:0` with `http.client` tests the rest.

**What must not change.** Escape every SSID with `html.escape`. Never echo, log or store a password in a page. Check the
Host on any `POST`. Keep a body under 4096 bytes. `join` runs on `POST` only. The list is not refreshed by the page
("Scan again" is out: scanning drops the phone while the box is the access point).

## Art packs

Both looks read art packs. A pack is a band's own pictures: `<root>/<Collection>/pack.json` and the PNG files it
names. The box reads two roots, in this order: `~/.gizzstream/art` (the owner's), then `timemachine/ui/art` (built in).
`artpack.py` reads them once, under one lock, and keeps the result. It writes nothing, and an update never touches the
owner's folder. The repo ships only original drawings. A band's logo, mascot or album art is never committed, and the
owner's images stay on the owner's box (GZ-D-036).

`pack.json` is format 1 and is at most 64 KB. The fields, with their limits:

```text
pack       1 (required)
title      text
replace    true: the folders after this one are not read (the built-in drawings stay out)
icon       a file name: the picture the dvd scene bounces
stencils   up to 8 of { file, size 40-112 (96), invert, scenes [names] }
sprites    up to 8 of { file, frames 1-8, height 0-48, count 1-8, lane top|mid|bottom, speed 2-14,
             dir 1|-1, bob 0-10, gap 0-80, fps 0.5-6, colors keep|band|accent, outline, wallpaper,
             scenes [names] }
```

An image is at most 300 KB and 1024 px a side; a sprite is at most 48 px high and 120 px wide. `scenes` limits an item to
those scenes. A bad file or entry is dropped with one log line (the band, the entry and a fixed reason, never a path).

**The four uses.** A stencil is a one-color shape. A sprite is a small flat-color picture.

- Stencil: the band's mark, laid into a scene's index image so it shows in the scene's shifted colors (the `SHIFT`
  scenes) or as a flat glow (the `GLOW` scenes). `lino` swaps its inks inside the shape and cannot fade, so its mark is
  on or off.
- Parade: a row of sprites crossing the finished picture.
- Wallpaper: `roses` and `flash` draw the band's sprites as a drifting sheet.
- Icon: `dvd` bounces the band's icon, else a stencil, else a small record.

`roses`, `flash` and `dvd` take no stencil and no parade (`overlay.BARE`), and `drip`, `stars` and `fuse` take a parade
only.

**The 80 s clock.** The overlay's time is the live scene's own, in seconds since it came on screen, and it repeats every
80 s (a scene that runs on keeps its clock, so its cycle advances).

```text
  0-10 s    nothing
 10-12 s    the stencil fades in, in 8 steps
 12-38 s    it holds
 38-40 s    it fades out
 40-44 s    nothing
 44-78 s    the parade crosses (sped up if it must, to be off screen by 78 s)
 78-80 s    nothing
```

Stencil rows stay above y 118 and sprites never go below y 121, so the progress line is never covered. The pick of
stencil and sprite is fixed by the collection, the date, the track, the step and the cycle, so the same show looks the
same on every box. While the caption shows, nothing is drawn. In a melt the old scene keeps its own overlay.

**Where it is made.** `overlay.py` holds the tables and `Overlay`. `screens.scene_frame(sc, t, overlay=None)` calls
`overlay.index` on the index image before `smooth_rgb` and `overlay.paint` after `fog`. Only the ambient run passes an
overlay (`anim._AmbientRun`); Opening, its pre-built frames, Travel, Landing and Closing draw none, and the pre-built
frames are unchanged. `anim._live` makes the overlay with the live scene and drops it with it.

**Never on the render thread.** Converting a pack and making the fade tables (`mask * k // 8`, k = 0 to 8, uint8, once
per converted pack) run only on `ui-prebuild`: `ArtWarm` when a show is chosen, and `SceneWarm.build` for each next
scene. The render thread uses `artpack.peek`, `overlay.prepared` and `overlay.for_scene`, which never wait, read a file
or convert. If the pack is not ready, that visit has no overlay and a kept scene asks again on its next visit. A frame
allocates no float array.

**`art` in `ui.json`.** A bool, default `true`, read at start and applied by `settings.apply`. `false` turns stencils
and parades off. Wallpapers and the `dvd` icon still use the packs. In the paper look the two scenes that use a pack
are Band art and Bouncing icon; `false` leaves Band art out, and the icon stays. A value that is not a bool gets the
default and one log line.

**The tool.** `tools/art_pack.py` runs on the Mac, from the repo root, in Terminal (paths such as `~/Desktop` and
`~/Downloads` are on the Mac, not over SSH). It uses the repo's own reader, so the Mac and the box agree:

```text
~/.venvs/gizzstream/bin/python tools/art_pack.py add ~/gizz-art GratefulDead ~/Downloads/stealie.png
~/.venvs/gizzstream/bin/python tools/art_pack.py sheet ~/gizz-art ~/Desktop/sheet.png
~/.venvs/gizzstream/bin/python tools/art_pack.py push ~/gizz-art USER@BOX
```

- `add <root> <Collection> <image> [stencil|sprite] [<frames>] [dark]` cuts the picture's background, writes the files
  and the `pack.json` entries (and an icon) only inside `<root>/<Collection>/`, and prints what it made. It refuses a
  name that is not a plain band folder name, and writes nothing. It also refuses an existing `pack.json` it cannot use
  (not valid JSON, not an object, or `stencils` / `sprites` that is not a list, or an entry that is not an object): it prints
  `pack.json in <folder> is not valid; fix it or remove it`, exits 1 and writes nothing. A missing one starts a new pack.
- `check <root>` lists, for each band folder, its stencils and sprites, its size and every problem, with `artpack`'s own
  reasons. Exit 0 when clean, 1 on any problem or when no band folder holds a `pack.json`. A root that is itself one
  pack is not read.
- `sheet <root> <out.png> [--look now|paper]` draws the picture of how the packs look, one row for each band folder. The
  default is the paper look: the band's Band art and Bouncing icon, at 6 s of the scene. `--look now` draws today's
  look: the stencils and sprites over the band's scenes, with `overlay.py`. Both read `<root>`, then the built-in art,
  and never `~/.gizzstream/art`.
- `push <root> <user@host> [--dry-run]` runs `check` and stops if it fails, refuses a root with no pack, then runs two
  commands, each printed first, with no shell:

```text
rsync -av --delete [-n] <absolute root>/ <user@host>:.gizzstream/art/
ssh <user@host> sudo -n systemctl restart --no-block timemachine.service
```

  `--delete` only ever targets `.gizzstream/art/`, never `.gizzstream/`, which holds `ui.json` and the updater's files.
  A failed rsync stops before the restart. If the restart is refused it prints one line pointing to Menu > Restart and
  exits 1. `--dry-run` adds `-n` and skips the restart. Push copies everything under `<root>` (hidden files and other
  folders too) and `--delete` makes the box's `art/` folder match it, so keep only band folders in `<root>`; `check`'s
  total counts only band folders.

Exit codes: 0 done, 1 refused or failed (one plain line says why), 2 the command line is wrong. A bare call or `--help`
prints the flow in plain English.

## Timing the engine with `tools/pi_bench.py`

`tools/pi_bench.py` times the engine. It changes nothing on the device. Run it from the repo root, with no install.

On the Mac, math only. It takes under a minute:

```
~/.venvs/gizzstream/bin/python tools/pi_bench.py
```

For each scene it times one frame plus the panel conversion. It then times one spin frame of the record, and the
one-time record art of a new show.

On the Pi, with the screen as well. Stop the service first, and start it again afterwards:

```
cd ~/gizzstream
sudo systemctl stop timemachine
~/tm-env/bin/python tools/pi_bench.py --screen
sudo systemctl start timemachine
```

With `--screen` it also pushes frames to the panel and plays every scene at 20 frames a second. It opens the panel
through `Display` at full brightness, keeps the psychedelic offset, reads the colour order with `screen_flags` and
leaves the panel open at the end. Never use `--screen` on the Mac.

Flags:

- `--screen`: also run on the real display (Pi only).
- `--flip`: turn the picture around, for a box mounted upside down (rotation 270 instead of 90).
- `--rgb` or `--bgr`: set the panel's color order, if red and blue look swapped. Without either, the bench reads
  `~/.screen_desc`, as the classic screen does.

The output ends with a block that starts `--- paste this back ---`. Paste that block into the design thread; it sets
the frame rates and scene lists of the later builds. After the two math lines the block has four lines for the band
art (the numbers here are an example from a Mac):

```text
first-frame ms: swirl=0 sunburst=0 ... fuse=2
overlay ms: stencil=0.03 sprites=0.01
ambient picture ms: plain=0.5 stencil=0.6 sprites=0.6
art packs: 5 bands converted in 42 ms, +3.5 MB
```

- `first-frame ms`: the first frame of a fresh scene, for every name in `scenes.SCENES` (28), Grateful Dead 5/8/1977.
- `overlay ms`: `Overlay.index` (stencil) and `Overlay.paint` (sprites) alone, over `swirl`.
- `ambient picture ms`: the whole scene picture over `swirl` (`screens.scene_frame` and the panel conversion), plain,
  with the stencil and with the sprites. The target on the Pi is 6 ms or less with the stencil or the sprites.
- `art packs`: how many bands' packs were converted from scratch (every folder in the built-in art, plus the box's own
  art for the same bands), the time, and the growth in memory. On the Pi that is the resident memory (`VmRSS`); on the
  Mac only the peak is available, so it is the peak's growth.
- A stencil or sprites value reads `-` when the band has no pack. The pack lines run first, before the math lines, so
  the conversion is timed from cold.

## The parity fixture

The tests compare the package with data made from the design package. For the screens, the reference is a set of PNG
files in `test/reference/ui/` (68 screens and 6 strips). For the engine, it is a stored file,
`test/fixtures/ui_engine_golden.npz.xz`. The tests read only these, never `plans/`. To make the engine file again, from
the repo root:

```
~/.venvs/gizzstream/bin/python test/fixtures/make_ui_engine_golden.py
```

The script runs the design's own code and imports nothing from `timemachine`, so the package cannot grade itself.
Running it twice gives the same file. Regenerate it only when numpy or Pillow changed and a parity failure shows the
difference is theirs, not the code's.

The tests need numpy, Pillow and pytest. See `DEVELOP.md` for the test environment.
