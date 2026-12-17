# Decision memo: viz-scenes (choices the brief leaves open; its Rulings stand)
1. **Whose art the `roses` and `flash` wallpapers show on another band's show.** Brief gap: ruling 11 says they "draw the band's sprites", but song cues send any band to `roses` (a Phish `Rosalie`, a JRAD or Dead & Co `Scarlet Begonias`), and JRAD, DSO and Dead & Co have no built-in art. The reference always draws Dead art in `roses` and Billy art in `flash`. Dead and Billy shows look the same under all three.
   - a) The show's own band's art if it has any, else the scene's own set. Phish `Rosalie` shows Phish donuts on the midnight blue; a JRAD, DSO or Dead & Co `Scarlet Begonias` shows the Dead roses. Art you add for a band shows up there too.
   - b) Always the Dead set in `roses` and the Billy set in `flash`, as in the reference. `Rosalie` always shows roses; another band's own wallpaper art is never used.
   - c) Only the show's own band's art. A JRAD, DSO or Dead & Co `Scarlet Begonias` shows a blue sheet of small dots with no pictures.
   - Recommendation: a.

## Facts from the brief check
- **H2 and H4, "skip to a track" / "skip tracks":** any control closes ambient, and it reopens on the show's home scene. To see a cue melt, start the track before the cue song, let ambient come up, and let that track run out. The spec will word the checks that way.
- **H3, "a Dead & Co show looks exactly as before":** true for its record, colors and scene list. In ambient, song cues and the deep scenes after 9 minutes apply to every band, so a melt there can differ.
- **Sonos:** the room's queue leaves out tracks with no web file (set-break silence). After one, the title the box knows can be off, so a cue or the "last track comes home" rule can miss. The screens have this today; this build does not change it.
- **Travel** keeps the band's colors, with no eras, because the brief leaves Travel untouched. Billy's and Panic's new base colors do reach it.
- **Reference pictures** are compared with a tolerance (mean difference under 2, fewer than 10 pixels far off), not pixel for pixel as the brief says.
- **Show-end overlap:** that branch also changes `adapters.py` and `menus.py`. GZ-D-029 and D-542 to D-544 exist only there, so this build's numbers (GZ-D-030, D-545 on) leave a gap until it merges.
- **Confirmed by running the reference:** 5/8/1977 gets `tiedye` as its home scene, and the new accents sit 48 (Billy) and 41 (Panic) degrees from the amber.

Reply with the numbers you want changed, or 'as recommended'.

Owner answer:
as recommended
