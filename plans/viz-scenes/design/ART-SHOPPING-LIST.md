# Your band art: what to save and how it gets on a box

You do not need to prepare the images. Any picture works as it comes: PNG, JPG, WebP or GIF, any size from
about 300 px up, on a plain or transparent background. The tool does the sizing, colors and format.

## What makes a good pick

- **Flat color beats photos.** A logo, a sticker design, a poster element. Not a photo of a shirt.
- **One thing per picture**, with some plain space round it (white, black or transparent all work).
- **Bold beats fine.** It ends up 30 to 110 pixels tall. Thin lines and small lettering vanish.

## What to save (one file each is plenty to start)

| Band | Save these | Where they show up |
| --- | --- | --- |
| Grateful Dead | Steal Your Face; a single dancing bear; a terrapin | the mark inside the tie-dye; a row of bears along the bottom; all of them on the roses wallpaper; the bouncing icon |
| King Gizzard | the gator logo | inside the nonagon and the scales; swimming across; the bouncing icon |
| Phish | the band logo (the donuts are already built in) | inside the rings and the linocut; the bouncing icon |
| Billy Strings | a goat or poster element you like (a flash set is already built in) | on the flash sheet; inside the sunburst; the bouncing icon |
| Widespread Panic | the Note Eater | inside the liquid and the fire; across the bottom; the bouncing icon |

The newest stencil you add to a band becomes its bouncing icon. To pick another, set `"icon": "file.png"`
in that band's `pack.json`.

## Three commands (on the Mac, from the folder with `gizz_art.py`)

```text
# 1. take a picture in (repeat for each; folder names must match the band names below)
PYTHONPATH=~/dev/gizzstream python gizz_art.py add ~/gizz-art GratefulDead ~/Downloads/stealie.png

# 2. see exactly how everything will look on the panel
PYTHONPATH=~/dev/gizzstream python gizz_art.py sheet ~/gizz-art ~/Desktop/sheet.png

# 3. put it on a box
rsync -av --delete ~/gizz-art/ USER@BOX:.gizzstream/art/ && ssh USER@BOX sudo systemctl restart timemachine
```

Band folder names: `GratefulDead`, `KingGizzardAndTheLizardWizard`, `Phish`, `BillyStrings`, `WidespreadPanic`.

- Want it only as the one-color mark, or only as the little picture? Put `stencil` or `sprite` at the end of
  command 1.
- If the mark's inside goes missing because its lines are navy or another dark color, not black, put `dark`
  at the end of command 1.
- Your pictures are added in front of the built-in drawings; they do not replace them.
- If a picture comes out wrong on the sheet, it is almost always a busy background. Try a cleaner copy.
- Step 3 works once the art system is built into the box (brief 2). Steps 1 and 2 work today.
