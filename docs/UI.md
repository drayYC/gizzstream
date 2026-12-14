# The new UI (`timemachine/ui/`)

## What it is

The new UI is a redesign of the Time Machine's screen. It is black, each band gets its own colors, and every show gets
a generated "record" picture. The picture can also fill the screen as moving art.

**The box uses one piece of it.** The classic screen uses the press guard from `input.py`, which ignores a second press
of one button that comes too soon after the first. Nothing else is used yet. The package holds the parts that later
builds draw with: colors, bands, fonts, nine art scenes, record art, the dithering that turns pictures into what the
panel can show, the input model, text helpers, and every screen as a function. The screens are not shown on the box
yet. The box looks the same as before. One classic file changed: in `timemachine/controls.py`, `_getfontsize` can now
measure text that has a line break, where a newer `raqm` text layout refused to. Fonts, sizes and drawing are the
same. The new UI lands as six builds (GZ-D-021); this page is kept up to date as each one arrives.

Everything is a pixel-exact port of the design package in `plans/ui-engine/design/` (`gizz_viz.py` and part of
`gizz_ui.py`). Where code and the design differ on a pixel, the design wins (GZ-D-025).

numpy is required. On the Pi it comes from apt (`python3-numpy`).

## Layout

The package is `timemachine/ui/` (GZ-D-022). Later builds add modules next to the first seven.

| Module | Holds | State |
| --- | --- | --- |
| `__init__.py` | A docstring only. It imports nothing. | exists |
| `theme.py` | Colors, bands and their overrides, date format, fonts. | exists |
| `viz.py` | The engine core: random stream, palettes, geometry, `Scene` base class, panel conversion. | exists |
| `scenes.py` | The nine art scenes and which scenes each band uses. | exists |
| `records.py` | Record art, the round record and the cached art of a show. | exists |
| `input.py` | Dial and button input. | exists |
| `text.py` | Text drawing helpers, title cleaning and tape rows. | exists |
| `screens.py` | The screens, as functions. | exists |
| `display.py` | Pushing pictures to the panel. | not yet |
| `render.py` | The renderer. | not yet |
| `app.py` | The app that ties it together. | not yet |
| `settings.py` | Reading and saving `~/.gizzstream/ui.json` (GZ-D-024). | not yet |
| `adapters.py` | Links to the rest of the program. | not yet |
| `menus.py` | The menus. | not yet |

The option `UI` (`"classic"` or `"gizz"`) will choose the screen (GZ-D-023). It does not exist yet.

Each of the seven modules that exist can be imported on its own. Importing draws nothing, reads no font and touches no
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

## Input model

`input.py` turns raw presses and turns of the knobs into a few clear events. The screens will read those events. It uses
the standard library only, so the classic screen can load it without delay.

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

## Screens

`timemachine/ui/screens.py` holds every screen as a pure function. The same arguments give the same 160x128 RGB
picture. A screen never reads the archive, the player or the clock. Time and turn of the record are arguments. The
caller runs `viz.to_panel` on the finished picture. Nothing in the app imports `screens.py` or `text.py` yet.

Every state of the design has a reference picture in `test/reference/ui/`. Each docstring in `screens.py` names its
states and its reference pictures.

| State | Function | Reference pictures |
| --- | --- | --- |
| Starting up, Loading, Shutting down, Restarting | `boot` | `S01-boot-wifi`, `S01b-boot-wifi-slow`, `S02-loading`, `S13c-shutting-down`, `S13d-restarting` |
| Collecting shows | `collecting` | `S03-collecting` |
| Dial, with the year range | `dial` | `S04a-dial-first-run`, `S04b-dial`, `S04b2-dial-rolling`, `S04c-dial-noshow`, `S04d-dial-noyear`, `S04e-dial-while-playing`, `S04f-dial-today`, `S15-dial-year-range` |
| Fetching a show, Random show | `travel`, `travel_years` | `S05-travel`, `S09-travel-random` |
| Select to Playing | `landing` | strip `A3-landing` |
| Playing, Paused, Stopped, End of show | `playing`, `playing_ui` | `S06a-playing`, `S06b-playing-sonos`, `S06c-playing-generic`, `S06d-playing-noband`, `S06e-seek`, `S06f-offline`, `S07a-paused`, `S07b-stopped`, `S07c-ended` |
| Holding Play/Pause | `hold_bar` | `S06g-hold` |
| Ambient art, and the way in and out | `ambient`, `opening`, `closing`, `scene_for`, `scene_frame` | `S20a-ambient`, `S20b-ambient-title`, `S20c-ambient-gizz`, strips `A13-opening`, `A14-closing` |
| Tapes of a date | `tape_list` | `S08-tape-list` |
| Menu | `main_menu` | `S10a-menu`, `S10b-menu-scrolled`, `S10c-menu-end` |
| Artist and Speaker lists | `list_menu` | `S11a-artist`, `S11b-artist-scrolled`, `S16a-speaker-searching`, `S16b-speaker`, `S16c-speaker-none` |
| Switching band | `switching` | `S11c-switching` |
| Info | `info` | `S12-info` |
| Shut down? and Restart? | `confirm` | `S13a-confirm-shutdown`, `S13b-confirm-restart` |
| Short messages | `notice` | `S16d-speaker-set`, `S17-sonos-missing`, `S18-fetch-failed`, `S19-no-wifi` |

Two more strips are drawn by functions above: `A1-record-spin` by `playing`, and `A12-reel-roll` by `dial`. That is 46
pictures and 6 strips.

### The two views

A screen is given a view, never the archive. Both are frozen dataclasses in `screens.py`.

- `ShowView` is one show and its playing state: `collection`, `date` as `(month, day, year)`, `venue`, `track` (the raw
  title; the screens clean it), `n` and `N` (position of the track, and tracks in the show), `frac` (progress through
  the track, 0 to 1), `sbd`, `flac`, `room` (a Sonos room, or empty for the box's own jack), `offline`, `tapes` (over 1
  is shown on the Dial) and `year_text` (a range such as `1977–79`, in place of the year).
- `RowView` is one row of a menu: `text`, `value` (the second line of `main_menu`), `kind` (`item`, `back`, `muted` or
  `searching`), and for `list_menu` a mini record made from `collection`, `palette` and `scene`.

Missing or odd values do not raise. A `frac` that is `None` counts as 0. A `venue` that is `None` or empty shows
`Venue unknown`. An empty list of rows draws the frame and the title.

### Scenes: make one, keep it, pass it in

`scene_for` makes a new scene on every call. It keeps no cache. Eight of the nine scenes give the same picture for the
same time either way. `trails` builds on its earlier frames, so a new scene at every frame would look wrong.

So the caller makes a scene once when a screen starts, keeps it while that screen is shown, and passes it as `sc` to
`travel`, `opening` and `ambient`. The app that draws the frames does this.

### Text in screens

- Every text a caller gives is made one line first (`text.one_line`). A line break or control character becomes one
  space, because `raqm` raises an error on a line break and archive titles can hold one.
- Long text is cut with `…` so that nothing leaves the picture. Where the design had no rule, a limit was chosen. The
  venue on Playing is one line. On the Dial it is two lines.
- Track titles are cleaned by `text.clean_track(title, n)`: it removes web addresses, a file ending such as `.flac`, a
  file-name prefix such as `gd1977-05-08d1t02`, and a leading track number such as `03` or one equal to the position. An empty title
  or `Untitled` becomes `Track n`. A title that looks fine is left alone.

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

The tests compare the package with data made from the design package. For the screens, the reference is a set of PNG
files in `test/reference/ui/` (46 screens and 6 strips). For the engine, it is a stored file,
`test/fixtures/ui_engine_golden.npz.xz`. The tests read only these, never `plans/`. To make the engine file again, from
the repo root:

```
~/.venvs/gizzstream/bin/python test/fixtures/make_ui_engine_golden.py
```

The script runs the design's own code and imports nothing from `timemachine`, so the package cannot grade itself.
Running it twice gives the same file. Regenerate it only when numpy or Pillow changed and a parity failure shows the
difference is theirs, not the code's.

The tests need numpy, Pillow and pytest. See `DEVELOP.md` for the test environment.
