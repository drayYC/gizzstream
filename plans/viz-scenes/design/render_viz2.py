"""Renders the pass-2 reference frames and the review media (design reference, 2026-12-16, revision B).

    PYTHONPATH=~/dev/gizzstream python render_viz2.py            # frames/ (committed with the spec)
    PYTHONPATH=~/dev/gizzstream python render_viz2.py --review   # also review/ (for Dray; do not commit)

frames/<scene>-strip.png   six frames at 160x128, exactly the dithered RGB565 the panel shows (t = 0, 2, 4, 8, 16, 32 s)
frames/band-<name>.png     a band's scenes in its palette, then stencil and parade frames from the built-in art
frames/eras.png            the era palettes on each band's home scene
frames/records.png         records of six shows per custom band
frames/palettes.png        every palette with its measured hues and the color rule it follows
"""
import math
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import gizz_art
import gizz_viz2 as v2
from timemachine.ui import records, theme, viz

HERE = os.path.dirname(os.path.abspath(__file__))
FRAMES = os.path.join(HERE, "frames")
REVIEW = os.path.join(HERE, "review")
BANDS = list(v2.BAND_SCENES2)
SHOWS = {
    "GratefulDead": [(5, 8, 1977), (8, 27, 1972), (7, 4, 1989), (2, 13, 1970), (10, 9, 1980), (6, 10, 1973)],
    "KingGizzardAndTheLizardWizard": [(10, 10, 2022), (6, 18, 2016), (8, 24, 2019), (6, 8, 2023), (11, 1, 2024), (4, 2, 2017)],
    "Phish": [(12, 31, 1995), (8, 17, 1997), (12, 30, 1999), (7, 25, 2017), (4, 18, 2024), (11, 22, 1994)],
    "BillyStrings": [(2, 24, 2024), (10, 31, 2023), (7, 14, 2022), (5, 6, 2021), (12, 31, 2024), (3, 3, 2020)],
    "WidespreadPanic": [(10, 31, 2000), (4, 18, 1998), (6, 24, 2011), (7, 2, 1999), (12, 31, 2015), (9, 1, 1996)],
}
TIMES = (0, 2, 4, 8, 16, 32)
SHORT = {"GratefulDead": "Grateful Dead", "KingGizzardAndTheLizardWizard": "King Gizzard", "Phish": "Phish",
         "BillyStrings": "Billy Strings", "WidespreadPanic": "Widespread Panic", "DeadAndCompany": "Dead & Co",
         "JoeRussosAlmostDead": "JRAD", "DarkStarOrchestra": "DSO"}


def band_of(name):
    return next((b for b in BANDS if name in v2.BAND_SCENES2[b]), "GratefulDead")


def scene_for(name, band, date=None):
    date = date or SHOWS[band][0]
    return v2.make_scene2(name, band, date, v2.era_palette(band, date))


def run(scene, t_end, step=0.25, t_from=0.0):
    """Step a scene forward so history scenes build up as they do on the box; return the frame at t_end."""
    t = t_from
    idx = scene.frame(t)
    while t < t_end - 1e-6:
        t = min(t_end, t + step)
        idx = scene.frame(t)
    return idx


def panel(scene, idx):
    return viz.to_rgb(scene, np.array(idx))


def pack(band):
    return gizz_art.Pack(os.path.join(HERE, "art", band), v2.era_palette(band, SHOWS[band][0]), v2.band_look(band)[0])


def strips():
    for cls in v2.NEW:
        sc = scene_for(cls.name, band_of(cls.name))
        tiles, last = [], 0.0
        for t in TIMES:
            tiles.append(panel(sc, run(sc, t, t_from=last)))
            last = t
        Image.fromarray(np.hstack(tiles)).save(os.path.join(FRAMES, f"{cls.name}-strip.png"))


def overlay_frame(band, name, t, pk, stencil=None, sprite=None):
    sc = scene_for(name, band)
    ov = gizz_art.Overlay(pk, name, band, SHOWS[band][0])
    if stencil is not None and ov.stencils:
        ov.stencils = [pk.stencils[stencil % len(pk.stencils)]]
    if sprite is not None and ov.sprites:
        ov.sprites = [pk.sprites[sprite % len(pk.sprites)]]
    run(sc, t)
    return np.asarray(viz.to_panel(gizz_art.ambient_picture(sc, ov, t)))


def band_sheets():
    for band in BANDS:
        pk = pack(band)
        names = v2.BAND_SCENES2[band]
        row1 = [panel(sc, run(sc, 6.0)) for sc in (scene_for(n, band) for n in names)]
        takes = [n for n in names if n in gizz_art.SHIFT or n in gizz_art.GLOW]
        row2 = [overlay_frame(band, takes[0], 11.0, pk, 0), overlay_frame(band, takes[0], 24.0, pk, 0),
                overlay_frame(band, takes[1 % len(takes)], 24.0, pk, 1), overlay_frame(band, takes[2 % len(takes)], 24.0, pk, 0),
                overlay_frame(band, takes[0], 60.0, pk, None, 0), overlay_frame(band, takes[1 % len(takes)], 62.0, pk, None, 1),
                overlay_frame(band, takes[2 % len(takes)], 64.0, pk, None, 2)]
        width = max(len(row1), len(row2))
        blank = np.zeros((viz.H, viz.W, 3), np.uint8)
        row1 += [blank] * (width - len(row1))
        row2 += [blank] * (width - len(row2))
        Image.fromarray(np.vstack([np.hstack(row1), np.hstack(row2)])).save(os.path.join(FRAMES, f"band-{band}.png"))


def eras():
    rows = []
    for band, table in v2.ERAS.items():
        home = v2.BAND_SCENES2[band][0]
        tiles = []
        for first, colors in table:
            sc = viz.make_scene(home, band, (6, 1, first), colors)
            tiles.append(panel(sc, sc.frame(0.0)))
        tiles += [np.zeros((viz.H, viz.W, 3), np.uint8)] * (8 - len(tiles))
        rows.append(np.hstack(tiles))
    Image.fromarray(np.vstack(rows)).save(os.path.join(FRAMES, "eras.png"))


def record_textures(band):
    out = []
    for date in SHOWS[band]:
        home = v2.show_scenes2(band, date)[0]
        out.append(viz.texture(home, band, date, v2.era_palette(band, date)))
    return out


def record_sheet():
    im = Image.new("RGB", (6 * 104, 5 * 104), (0, 0, 0))
    for j, band in enumerate(BANDS):
        for i, tex in enumerate(record_textures(band)):
            rec = records.record(tex, 50, 0.5 * i, ring=v2.band_look(band)[0])
            im.paste(rec, (i * 104 + 2, j * 104 + 2), rec)
    viz.to_panel(im).save(os.path.join(FRAMES, "records.png"))


# ---------------------------------------------------------------- the color audit
def _font(size, name="Inter-SemiBold.otf"):
    return ImageFont.truetype(os.path.join(theme.FONTS_DIR, name), size)


def _contrast(c, on=(0, 0, 0)):
    def rel(v):
        ch = [x / 255 for x in v]
        ch = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in ch]
        return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2]
    a, b = rel(c), rel(on)
    return (max(a, b) + 0.05) / (min(a, b) + 0.05)


def palette_rows():
    """(label, accent, four colors, scheme) for every palette in use."""
    rows = []
    for band, table in v2.ERAS.items():
        for first, colors in table:
            rows.append((f"{SHORT[band]} {first}+", v2.band_look(band)[0], colors, v2.SCHEME[(band, first)]))
    for band in ("Phish", "BillyStrings", "WidespreadPanic", "DeadAndCompany", "JoeRussosAlmostDead", "DarkStarOrchestra"):
        acc, pal = v2.band_look(band)
        rows.append((SHORT[band], acc, pal, v2.SCHEME[(band, 0)]))
    return rows


def palette_sheet():
    rows = palette_rows()
    rh, w = 46, 800
    im = Image.new("RGB", (w, 34 + rh * len(rows)), (12, 12, 16))
    d = ImageDraw.Draw(im)
    d.text((10, 8), "Palettes: lead, second, third, dark  |  hues measured in OKLCH  |  accent on black (contrast)", font=_font(12, "Inter-Bold.otf"),
           fill=(255, 255, 255))
    amber_h = v2.hue_chroma(theme.AMBER)[0]
    for k, (label, acc, colors, scheme) in enumerate(rows):
        y = 34 + k * rh
        d.text((10, y + 6), label, font=_font(12, "Inter-Bold.otf"), fill=(255, 255, 255))
        d.text((10, y + 23), scheme, font=_font(10, "Inter-Medium.otf"), fill=(178, 178, 192))
        for i, c in enumerate(colors):
            d.rectangle((330 + i * 44, y + 5, 330 + i * 44 + 40, y + rh - 7), fill=tuple(int(v) for v in c))
        cx, cy, r = 548, y + rh // 2 - 1, 17  # the hue wheel
        d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=(70, 70, 84))
        for c in colors:
            h, chroma, _ = v2.hue_chroma(c)
            if chroma > 0.045:
                px, py = cx + r * math.cos(math.radians(h)), cy - r * math.sin(math.radians(h))
                d.ellipse((px - 4, py - 4, px + 4, py + 4), fill=tuple(int(v) for v in c), outline=(255, 255, 255))
        d.rectangle((590, y + 5, 630, y + rh - 7), fill=tuple(acc))
        gap = abs((v2.hue_chroma(acc)[0] - amber_h + 180) % 360 - 180)
        d.text((640, y + 6), f"accent {_contrast(acc):.1f}:1", font=_font(11), fill=(230, 230, 236))
        d.text((640, y + 23), f"{gap:.0f} deg from amber", font=_font(10, "Inter-Medium.otf"),
               fill=(178, 178, 192) if gap >= 25 else (255, 120, 120))
    im.save(os.path.join(FRAMES, "palettes.png"))


# ---------------------------------------------------------------- review media (not committed)
def _mp4(frames, path, fps=20, scale=3):
    h, w = frames[0].shape[:2]
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(fps),
           "-i", "-", "-vf", f"scale={w * scale}:{h * scale}:flags=neighbor", "-c:v", "libx264", "-pix_fmt", "yuv420p",
           "-crf", "21", path]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for f in frames:
        p.stdin.write(np.ascontiguousarray(f).tobytes())
    p.stdin.close()
    p.wait()


def _label(frame, text):
    im = Image.fromarray(frame)
    d = ImageDraw.Draw(im)
    w = d.textlength(text, font=_font(9, "Inter-Bold.otf"))
    d.rectangle((0, 0, w + 6, 12), fill=(0, 0, 0))
    d.text((3, 0), text, font=_font(9, "Inter-Bold.otf"), fill=(255, 255, 255))
    return np.asarray(im)


def scene_reel():
    frames = []
    for cls in v2.NEW:
        sc = scene_for(cls.name, band_of(cls.name))
        sc.frame(0.0)
        start = 2.0 if cls.name in ("scope", "strings", "infinity") else 0.0
        if cls.name == "dvd":
            start = sc.hits[0][0] - 3.2  # so the clip holds a corner
        run(sc, start)
        for i in range(100):
            frames.append(_label(panel(sc, sc.frame(start + i / 20)), cls.name))
    _mp4(frames, os.path.join(REVIEW, "new-scenes.mp4"))


def band_reels():
    for band in BANDS:
        pk = pack(band)
        names = v2.BAND_SCENES2[band]
        takes = [n for n in names if n in gizz_art.SHIFT or n in gizz_art.GLOW]
        frames = []
        plan = [(names[0], 0.0, 3.0, None, None), (takes[0], 9.5, 16.0, 0, None), (names[1], 2.0, 5.0, None, None),
                (takes[1 % len(takes)], 46.0, 56.0, None, 0), (names[2], 9.5, 15.0, 1, None), (names[3], 2.0, 5.0, None, None),
                (takes[2 % len(takes)], 48.0, 56.0, None, 1)]
        for name, t0, t1, stencil, sprite in plan:
            sc = scene_for(name, band)
            ov = gizz_art.Overlay(pk, name, band, SHOWS[band][0])
            if stencil is not None and ov.stencils:
                ov.stencils = [pk.stencils[stencil % len(pk.stencils)]]
            if sprite is not None and ov.sprites:
                ov.sprites = [pk.sprites[sprite % len(pk.sprites)]]
            run(sc, t0)
            for i in range(int((t1 - t0) * 20)):
                t = t0 + i / 20
                frames.append(np.asarray(viz.to_panel(gizz_art.ambient_picture(sc, ov, t))))
        _mp4(frames, os.path.join(REVIEW, f"band-{band}.mp4"))


def dvd_reel():
    """The bouncing icon for three bands, 14 s each, each clip timed to hold two corners."""
    frames = []
    for band in ("GratefulDead", "KingGizzardAndTheLizardWizard", "DarkStarOrchestra"):
        date = SHOWS.get(band, [(5, 5, 2019)])[0]
        sc = v2.make_scene2("dvd", band, date, v2.era_palette(band, date))
        gaps = [(b[0] - a[0], a[0]) for a, b in zip(sc.hits, sc.hits[1:]) if 5 < b[0] - a[0] < 9]
        start = (gaps[0][1] if gaps else sc.hits[0][0]) - 3.0
        for i in range(280):
            frames.append(panel(sc, sc.frame(start + i / 20)))
    _mp4(frames, os.path.join(REVIEW, "dvd.mp4"))


def record_reel():
    """Three records per band, spinning at 33 1/3 as on the Playing screen."""
    texes = {band: record_textures(band)[:3] for band in BANDS}
    frames = []
    for f in range(108):  # three turns
        im = Image.new("RGB", (5 * 104, 3 * 104), (0, 0, 0))
        for i, band in enumerate(BANDS):
            for j, tex in enumerate(texes[band]):
                rec = records.record(tex, 50, f * 0.1745, ring=v2.band_look(band)[0])
                im.paste(rec, (i * 104 + 2, j * 104 + 2), rec)
        frames.append(np.asarray(viz.to_panel(im)))
    _mp4(frames, os.path.join(REVIEW, "records-spinning.mp4"), scale=2)


MOOD = [
    ("King Gizzard: the alligator, the nonagon, Mind Fuzz, Lord of Lightning", "reptile skin; op-art that fuzzes the eye; storms", "scales, fuzz, storm + gator art", "LIVE", "scales", "fuzz"),
    ("Jim Pollock's linocuts (Phish)", "bold black line that swells, one or two inks, flecks of a hand pull", "lino", "LIVE", "lino", None),
    ("Phish: the donuts; Sphere's four states of matter", "rings; solid, liquid, gas, plasma as four looks", "rings, lino, liquid, aurora, plasma", "LIVE", "rings", "aurora"),
    ("Grateful Dead: tie-dye, roses, bolts", "spiral dye with white ties; roses and lightning as motifs", "tiedye, roses, storm + rose/bolt art", "LIVE", "tiedye", "roses"),
    ("Billy Strings: goats, traditional tattoo flash", "bold line, flat red, gold, green on cream", "flash + goat art; strings (scope)", "LIVE", "flash", "strings"),
    ("Widespread Panic: Light Fuse, Get Away", "fireworks; a warm run of orange on deep teal", "fuse, fire, liquid", "LIVE", "fuse", "liquid"),
    ("Jackson Pollock", "poured lines laid down stroke by stroke on raw canvas", "drip", "LIVE", "drip", None),
    ("Liquid light shows", "layers pushing into each other, bubbles, a bright rim", "liquid", "LIVE", "liquid", None),
    ("MilkDrop, G-Force", "last frame warped, a wobbling ring and a core on top", "milk", "LIVE", "milk", None),
    ("Demoscene", "fire, rotozoomer, a 3D starfield", "fire, rings/scales, stars", "LIVE", "fire", "stars"),
    ("Oscilloscope, Lissajous, Spirograph, harmonograph", "a beam on a graticule: knots, roses, pendulums, traces", "scope, strings, infinity", "LIVE", "scope", "infinity"),
    ("1960s San Francisco posters", "vibrating opposites", "Dead 1965 era palette; OKLab ramps", "PALETTE", None, None),
    ("The bouncing-logo screensaver", "the wait for a corner hit, which here comes about every 11 s", "dvd", "LIVE", "dvd", None),
    ("Copper bars, voxel landscapes", "hard bars moving up and down; 3D terrain", "cut: tearing risk; does not read at 160x128", "CUT", None, None),
    ("Fractal flames (Electric Sheep)", "millions of points a frame", "cut: pre-built only, and milk gives the look live", "CUT", None, None),
]


def mood_board():
    row_h, w = 70, 800
    im = Image.new("RGB", (w, 40 + row_h * len(MOOD)), (14, 14, 18))
    d = ImageDraw.Draw(im)
    d.text((14, 10), "Pass 2B mood board: source, what we take, where it lands", font=_font(16, "Inter-Bold.otf"), fill=(255, 255, 255))
    tint = {"LIVE": (120, 230, 140), "PALETTE": (255, 190, 40), "CUT": (255, 100, 100)}
    for k, (src, take, lands, verdict, one, two) in enumerate(MOOD):
        y = 40 + k * row_h
        d.line((14, y, w - 14, y), fill=(46, 46, 58))
        d.text((14, y + 8), src, font=_font(13, "Inter-Bold.otf"), fill=(255, 255, 255))
        d.text((14, y + 27), take, font=_font(11, "Inter-Medium.otf"), fill=(178, 178, 192))
        d.text((14, y + 44), "-> " + lands, font=_font(11), fill=(230, 230, 236))
        d.text((w - 190, y + 8), verdict, font=_font(11, "Inter-Bold.otf"), fill=tint[verdict], anchor="ra")
        for slot, scene in enumerate((one, two)):
            if scene:
                band = ("WidespreadPanic" if "Panic" in src else "BillyStrings" if "Billy" in src else
                        "Phish" if "Phish" in src else "KingGizzardAndTheLizardWizard" if "Gizzard" in src else band_of(scene))
                sc = scene_for(scene, band)
                thumb = Image.fromarray(panel(sc, run(sc, 9.0))).resize((80, 64), Image.LANCZOS)
                im.paste(thumb, (w - 180 + slot * 84, y + 3))
    im.save(os.path.join(REVIEW, "mood-board.png"))


if __name__ == "__main__":
    v2.register()
    os.makedirs(FRAMES, exist_ok=True)
    for old in os.listdir(FRAMES):
        os.remove(os.path.join(FRAMES, old))
    strips()
    band_sheets()
    eras()
    record_sheet()
    palette_sheet()
    if "--review" in sys.argv:
        os.makedirs(REVIEW, exist_ok=True)
        for old in os.listdir(REVIEW):
            os.remove(os.path.join(REVIEW, old))
        mood_board()
        scene_reel()
        band_reels()
        record_reel()
        dvd_reel()
    print("done")
