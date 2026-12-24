"""The redesigned UI engine: colors, art scenes, record art and panel dithering.

viz.py     engine core: random stream, palettes, geometry, scene base class, panel conversion.
theme.py   colors, bands and their overrides, date format and fonts.
scenes.py  the nine art scenes and which scenes each band draws from.
records.py record art, the spinning record and the cached art of a show.
text.py    one-line text, fitting and wrapping, chips, track-title cleaning and tape rows.
screens.py every screen as a pure function of a view, checked against reference pictures.
input.py   the input model, the board adapter and the press guard.
display.py the panel: block pushes, the backlight and the screen flags. Standard library on import.
render.py  the renderer: draws and picks the frame rate; in today's look it also pushes and fades the light.
anim.py    the requests the renderer takes, and the animation each one runs.
push.py    the paper look's way of sending: a second renderer, with a thread that sends whole pictures.
papermoon/ the paper look's drawing code, as delivered; no screen of the app uses it yet.
app.py     the program for `UI: gizz`: the threads and the wiring to the board, archive and players.
states.py  the screen state machine, pure: events and a clock in, requests out.
adapters.py the archive, the players, the network and the date logic behind small interfaces.
settings.py the `ui.json` file: checked settings and band overrides.
prebuild.py the transitions built ahead as panel bytes, on a thread of their own.
menus.py   the menu levels a Month press opens, pure like states.py, which delegates to it.
optionsfile.py the keep-every-key write of the options file, standard library only.

`UI: gizz` runs app.py. The classic UI uses only the press guard in input.py and the screen flags in
display.py. See docs/UI.md.
"""
