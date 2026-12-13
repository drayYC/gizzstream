# The new UI (`timemachine/ui/`)

## What it is

The new UI is a redesign of the Time Machine's screen. It is black, each band gets its own colors, and every show gets
a generated "record" picture. The picture can also fill the screen as moving art.

**Nothing in the box uses it yet.** The package only holds the parts that later builds draw with: colors, bands, fonts,
nine art scenes, record art and the dithering that turns pictures into what the panel can show. No existing module
imports it, and the classic screen is unchanged. The new UI lands as six builds (GZ-D-021); this page is kept up to date
as each one arrives.

Everything is a pixel-exact port of the design package in `plans/ui-engine/design/` (`gizz_viz.py` and part of
`gizz_ui.py`). Where code and the design differ on a pixel, the design wins (GZ-D-025).

numpy is required. On the Pi it comes from apt (`python3-numpy`).

## Layout

The package is `timemachine/ui/` (GZ-D-022). Later builds add modules next to the first four.

| Module | Holds | State |
| --- | --- | --- |
| `__init__.py` | A docstring only. It imports nothing. | exists |
| `theme.py` | Colors, bands and their overrides, date format, fonts. | exists |
| `viz.py` | The engine core: random stream, palettes, geometry, `Scene` base class, panel conversion. | exists |
| `scenes.py` | The nine art scenes and which scenes each band uses. | exists |
| `records.py` | Record art, the round record and the cached art of a show. | exists |
| `input.py` | Dial and button input. | not yet |
| `text.py` | Text drawing helpers. | not yet |
| `screens.py` | The screens. | not yet |
| `display.py` | Pushing pictures to the panel. | not yet |
| `render.py` | The renderer. | not yet |
| `app.py` | The app that ties it together. | not yet |
| `settings.py` | Reading and saving `~/.gizzstream/ui.json` (GZ-D-024). | not yet |
| `adapters.py` | Links to the rest of the program. | not yet |
| `menus.py` | The menus. | not yet |

The option `UI` (`"classic"` or `"gizz"`) will choose the screen (GZ-D-023). It does not exist yet.

Each of the four modules that exist can be imported on its own. Importing draws nothing, reads no font and touches no
hardware. The one link back from `viz` to `scenes` is made inside `show_scenes` and `make_scene`, so there is no import
circle.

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
| `BillyStrings` | Billy Strings | 255, 100, 210 | 2012 to 2026 |
| `WidespreadPanic` | Widespread Panic | 255, 150, 30 | 1986 to 2026 |
| `Phish` | Phish | 60, 160, 255 | 1983 to 2026 |

Any other collection still works. Its accent and palette come from its name, so they stay the same on every machine.
The screen name is the collection name with a space before each capital after the first letter. The accent never lands
near the amber used for "what you are turning" (GZ-D-007). `theme.NEUTRAL` holds the four colors used at boot and for
"All bands".

Each band also has a list of scenes (`scenes.BAND_SCENES`). A band that is not in the table uses `scenes.GENERAL`.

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

- Every field is optional. A field that is left out, `None` or empty keeps its normal value.
- It works for known bands and for unknown ones.
- Colors may be lists; they come back as tuples. The mapping and the built-in table are never changed.
- Functions that take it: `theme.band(collection, overrides)` for name, accent and palette;
  `theme.year_range(collection, overrides)` for years; `scenes.band_scenes(collection, overrides)` and
  `viz.show_scenes(collection, date, overrides)` for scenes.
- A scene name in an override is not checked when it is read. `viz.make_scene` raises `KeyError` for a name that does
  not exist.

Nothing reads this mapping from a file yet. A later build (the settings build) will fill it from
`~/.gizzstream/ui.json`, so adding a band will need no code.

## Adding a scene

A scene is a class that draws one picture per frame, from the time in seconds.

- A scene returns an 8-bit **index** image: which of 256 palette entries each pixel shows.
- `setup()` runs once. It builds the tables: angles, distances, sine tables. `self.g` is the pixel grid and `self.rng`
  is a random stream seeded from the show.
- `frame(t)` runs on every frame. It does a few whole-array adds and table lookups, then returns a `uint8` array of
  shape `(h, w)`.
- The palette is `self.pal`. One lookup turns indexes into the dithered colors the panel shows.

The helpers you need are public in `timemachine.ui.viz`:

- `u8(a)` wraps numbers to 0..255 as `uint8`.
- `phase(a)` turns radians into 0..255.
- `sin_lut(amp)` is a 256-entry sine table of `uint8` offsets.
- `time_phase(t, rate)` turns time into a phase step.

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

Rules for a scene:

1. No per-pixel Python loops.
2. No float arrays made in `frame()`. Python floats and numpy scalars are fine, and so is writing into a buffer made in
   `setup()`.
3. It must work for any `Geom`: the full screen (`Geom()`, 160 by 128) and the square texture
   (`Geom.square(200)`, used for record art).

Draw random numbers only in `setup()`. Their order fixes every later value, so moving one changes the art of every show.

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
`timemachine/fonts/licenses/` (`LeagueGothic-OFL.txt` and `Inter-OFL.txt`). The three older fonts in the same folder
(`ariallgt.ttf`, `DejaVuSansMono-Bold.ttf`, `FreeMono.ttf`) are not covered by those texts. See
`timemachine/fonts/README.md`.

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

With `--screen` it also pushes frames to the panel and plays every scene at 20 frames a second. Never use `--screen` on
the Mac.

Flags:

- `--screen`: also run on the real display (Pi only).
- `--flip`: turn the picture around, for a box mounted upside down (rotation 270 instead of 90).
- `--rgb` or `--bgr`: set the panel's color order, if red and blue look swapped. Without either, the bench reads
  `~/.screen_desc`, as the classic screen does.

The output ends with a block that starts `--- paste this back ---`. Paste that block into the design thread; it sets
the frame rates and scene lists of the later builds.

## The parity fixture

The tests compare the package with data made from the design package, kept in
`test/fixtures/ui_engine_golden.npz.xz`. The tests read only that file, never `plans/`. To make it again, from the repo
root:

```
~/.venvs/gizzstream/bin/python test/fixtures/make_ui_engine_golden.py
```

The script runs the design's own code and imports nothing from `timemachine`, so the package cannot grade itself.
Running it twice gives the same file. Regenerate it only when numpy or Pillow changed and a parity failure shows the
difference is theirs, not the code's.

The tests need numpy, Pillow and pytest. See `DEVELOP.md` for the test environment.
