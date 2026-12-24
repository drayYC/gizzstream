#!/usr/bin/env python3
"""Put your own band art on a gizz box. Run it on the Mac, in Terminal (not over SSH: paths such as
~/Desktop and ~/Downloads are on the Mac).

Three commands, in this order:

    ~/.venvs/gizzstream/bin/python tools/art_pack.py add ~/gizz-art GratefulDead ~/Downloads/stealie.png
    ~/.venvs/gizzstream/bin/python tools/art_pack.py sheet ~/gizz-art ~/Desktop/sheet.png
    ~/.venvs/gizzstream/bin/python tools/art_pack.py push ~/gizz-art USER@BOX

  add    takes one picture (PNG, JPG, WebP or GIF, any size, plain or clear background) into the folder of a
         band inside your art folder, and writes the files and the pack.json that go with it. Repeat for each
         picture. Put `stencil` or `sprite` after the picture to use it one way only, a number for a strip of
         that many frames, and `dark` if its lines are navy or another dark color, not black.
  sheet  draws a picture of how the art will look on the panel: each band's Band art and bouncing icon in the
         paper look, or with `--look now` everything in today's look.
  push   checks the folder, copies it to the box, and restarts the box's screen.

and one to use any time:

    ~/.venvs/gizzstream/bin/python tools/art_pack.py check ~/gizz-art

  check  lists what each band folder holds and everything wrong with it. Exit 0 when it is clean, 1 when not.

Band folder names: GratefulDead, KingGizzardAndTheLizardWizard, Phish, BillyStrings, WidespreadPanic.
Exit codes: 0 done, 1 refused or failed (one plain line says why), 2 the command line is wrong.

This file imports the timemachine package only inside functions, as tools/pi_bench.py does.
"""
import argparse
import contextlib
import json
import logging
import os
import shlex
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# The repo root goes first so that "python tools/art_pack.py" finds the package in a plain clone.
sys.path.insert(0, ROOT)

ARTPACK_LOGGER = "timemachine.ui.artpack"  # its problems are printed by `check`, not logged a second time
KINDS = ("stencil", "sprite", "both")
SHEET_HINT = "~/.venvs/gizzstream/bin/python tools/art_pack.py sheet"


# ---------------------------------------------------------------- taking an image as it comes
def _cut_background(im, tolerance=40):
    """An RGBA copy with the background made clear. An image that already has transparency is kept as is.

    The background is whatever plain color runs round the border. A "transparent" checkerboard that was saved
    into the picture (two light grays in squares) counts as one background. Only background that is joined to
    the border is cut, so white inside the art stays."""
    import numpy as np
    from PIL import Image, ImageDraw, ImageFilter

    im = im.convert("RGBA")
    if im.getchannel("A").getextrema()[0] < 250:
        return im
    rgb = np.asarray(im.convert("RGB")).astype(np.int32)
    h, w = rgb.shape[:2]
    border = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
    keys, counts = np.unique(border // 8, axis=0, return_counts=True)
    order = np.argsort(-counts)
    grounds = [keys[order[0]] * 8 + 4]
    if len(order) > 1 and counts[order[1]] > 0.2 * len(border):  # a second common border color: a checkerboard
        second = keys[order[1]] * 8 + 4
        if second.min() > 150 and grounds[0].min() > 150 and (second.max() - second.min()) < 24:
            grounds.append(second)
    like = np.zeros((h, w), bool)
    for ground in grounds:
        like |= np.abs(rgb - ground).sum(axis=2) < tolerance
    if len(grounds) == 2:  # and the soft seams between the squares
        low, high = np.minimum(*grounds) - 10, np.maximum(*grounds) + 10
        flat = (rgb.max(axis=2) - rgb.min(axis=2)) < 14
        like |= flat & (rgb >= low).all(axis=2) & (rgb <= high).all(axis=2)
    field = Image.fromarray(np.where(like, 255, 0).astype(np.uint8)).copy()  # a copy, so it can be filled
    step_x, step_y = max(1, w // 40), max(1, h // 40)
    edge = [(x, y) for x in range(0, w, step_x) for y in (0, h - 1)] + [(x, y) for y in range(0, h, step_y) for x in (0, w - 1)]
    for xy in edge:
        if field.getpixel(xy) == 255:
            ImageDraw.floodfill(field, xy, 128)
    clear = np.asarray(field) == 128
    # one pixel more, to take the pale fringe a soft edge leaves behind
    clear = np.asarray(Image.fromarray(np.where(clear, 255, 0).astype(np.uint8)).filter(ImageFilter.MaxFilter(3))) > 0
    out = np.dstack([np.asarray(im.convert("RGB")), np.where(clear, 0, 255).astype(np.uint8)])
    return Image.fromarray(out, "RGBA")


def _to_stencil(im, lines="black"):
    """A white-on-clear shape from any cut-out image, and a word on how it was read.

    Art that is mostly one dark color is the shape itself. Art in several colors becomes its whole outline,
    with its black lines cut back in so the inside still reads. `lines="dark"` also cuts dark colors (a navy
    outline, say), for art whose lines are not black."""
    import numpy as np
    from PIL import Image

    a = np.asarray(im).astype(np.int32)
    solid = a[..., 3] > 128
    light = (a[..., 0] * 30 + a[..., 1] * 59 + a[..., 2] * 11) // 100
    dark = solid & (light < 72)
    black = solid & (a[..., :3].max(axis=2) < 84)
    share = dark.sum() / max(1, solid.sum())
    cut = dark if lines == "dark" else black
    if share > 0.8:
        shape, how = dark, "dark art read as the shape"
    elif cut.sum() / max(1, solid.sum()) > 0.02:
        shape, how = solid & ~cut, "outline, with the %s lines cut in" % lines
    else:
        shape, how = solid, "outline"
    out = np.zeros(a.shape[:2] + (4,), np.uint8)
    out[shape] = (255, 255, 255, 255)
    return Image.fromarray(out, "RGBA"), how


def _cannot_write(error):
    print(f"cannot write {error.filename or 'the output'}: {error.strerror or error}")
    return 1


def _load_manifest(path, collection):
    """The pack.json at `path` ready to add to; a new one when the file is missing; None when it cannot be used
    (unreadable, not JSON, not an object, or `stencils` / `sprites` that is not a list of objects)."""
    try:
        with open(path, encoding="utf-8") as f:
            manifest = json.load(f)
    except (FileNotFoundError, NotADirectoryError):  # no pack.json; a file in the folder's place fails later, as a write
        return {"pack": 1, "title": "My " + collection + " art", "stencils": [], "sprites": []}
    except (OSError, ValueError):
        return None
    if not isinstance(manifest, dict):
        return None
    for key in ("stencils", "sprites"):
        entries = manifest.setdefault(key, [])
        if not isinstance(entries, list) or not all(isinstance(e, dict) for e in entries):
            return None
    return manifest


def add(root, collection, image_path, kind="both", frames=1, lines="black"):
    """Take any image into a band's pack: cut its background, trim it, size it, write the stencil and sprite
    files and their pack.json entries. Writes only inside <root>/<collection>/. Returns the exit code."""
    try:
        return _add(root, collection, image_path, kind, frames, lines)
    except OSError as error:  # the reads are caught where they happen; this is a file that could not be written
        return _cannot_write(error)


def _add(root, collection, image_path, kind, frames, lines):
    from PIL import Image

    from timemachine.ui import artpack

    root = os.path.expanduser(root)
    if artpack._key(collection, (root,)) is None:
        # Before anything is made: the name becomes a folder, and `..` or a slash would leave the art folder.
        print(f"not a band folder name: {collection}")
        return 1
    try:
        im = _cut_background(Image.open(os.path.expanduser(image_path)))
    except (OSError, ValueError, Image.DecompressionBombError):
        print(f"cannot read the picture: {image_path}")
        return 1
    box = im.getchannel("A").getbbox()
    if box is None:
        print("nothing left after the background was cut: is the picture on a plain background?")
        return 1
    folder = os.path.join(root, collection)
    manifest_path = os.path.join(folder, "pack.json")
    manifest = _load_manifest(manifest_path, collection)
    if manifest is None:  # before anything is written: a pack.json that cannot be used is the owner's to fix
        print(f"pack.json in {folder} is not valid; fix it or remove it")
        return 1
    os.makedirs(folder, exist_ok=True)
    name = "".join(ch if ch.isalnum() else "-" for ch in os.path.splitext(os.path.basename(image_path))[0].lower()).strip("-") or "art"
    if frames == 1:
        im = im.crop(box)
    side = min(512 * frames, artpack.MAX_SIDE)  # a larger file would be refused by the box's reader
    if max(im.size) > side:
        k = side / max(im.size)
        im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
    if kind in ("both", "sprite"):
        file = name + ".png"
        keep = im
        im.save(os.path.join(folder, file))
        while os.path.getsize(os.path.join(folder, file)) > artpack.MAX_FILE and max(im.size) > 96:  # too heavy: go smaller
            im = im.resize((max(1, im.width * 3 // 4), max(1, im.height * 3 // 4)), Image.LANCZOS)
            im.save(os.path.join(folder, file))
        im, small = keep, im
        manifest["sprites"] = [s for s in manifest["sprites"] if s.get("file") != file]
        fw = im.width / frames
        print(f"sprite   {file}  {small.width // frames}x{small.height} px source")
        tall = int(min(38, max(14, round(64 * im.height / fw))))  # no wider than about 64 px on the panel
        wide = tall * fw / im.height
        manifest["sprites"].insert(0, {"file": file, "frames": frames, "height": tall,
                                       "count": 4 if wide <= 40 else 3 if wide <= 56 else 2, "lane": "bottom",
                                       "speed": 7, "bob": 2, "gap": 14})
    if kind in ("both", "stencil") and frames == 1:
        shape, how = _to_stencil(im, lines)
        file = name + "-stencil.png"
        shape.save(os.path.join(folder, file))
        manifest["stencils"] = [s for s in manifest["stencils"] if s.get("file") != file]
        manifest["stencils"].insert(0, {"file": file, "size": 106})
        manifest["icon"] = file  # the newest stencil is also the band's bouncing icon
        print(f"stencil  {file}  ({how})")
    elif kind in ("both", "stencil"):
        print("no stencil: a stencil is made from one picture, not a strip of frames")
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
        f.write("\n")
    print(f"added to {manifest_path}. Now look at it:  {SHEET_HINT} {root} sheet.png")
    return 0


# ---------------------------------------------------------------- reading a folder of packs
def band_folders(root):
    """The sorted names of the sub-folders of `root` that hold a pack.json and are names a band may have.
    A root that is itself one pack has none: bands are read, not a lone pack."""
    from timemachine.ui import artpack

    try:
        names = sorted(os.listdir(root))
    except OSError:
        return []
    return [n for n in names
            if artpack._key(n, (root,)) is not None and os.path.isfile(os.path.join(root, n, "pack.json"))]


def _folder_bytes(folder):
    return sum(e.stat().st_size for e in os.scandir(folder) if e.is_file())


def check(root):
    """Print what each band folder holds and everything wrong with it. Returns 0 when every one is clean."""
    from timemachine.ui import artpack

    root = os.path.expanduser(root)
    bands = band_folders(root)
    if not bands:
        print(f"no band folder with a pack.json in {root}")
        return 1
    problems_found, total = 0, 0
    for band in bands:
        pack, problems = artpack.inspect(band, (root,))
        size = _folder_bytes(os.path.join(root, band))
        total += size
        stencils, sprites = (pack.stencils, pack.sprites) if pack else ([], [])
        print(f"{band}: {len(stencils)} stencils, {len(sprites)} sprites, {size / 1024:.0f} KB")
        for s in sprites:
            print(f"    sprite  {s['file']:22s} {s['w']}x{s['h']} px, {len(s['images'])} frame(s), row of {s['count']}")
        for s in stencils:
            print(f"    stencil {s['file']}")
        for kind, number, reason in problems:
            problems_found += 1
            print(f"    PROBLEM {kind} {number}: {reason}")
    print(f"total {total / 1024:.0f} KB on the card")
    return 1 if problems_found else 0


# ---------------------------------------------------------------- the contact sheet
SHEET_DATES = {"GratefulDead": (5, 8, 1977)}
SHEET_DATE = (10, 10, 2022)
GAP = 4  # pixels round each tile on the sheet
PAPER_SECOND = 6.0  # the moment of a paper look scene that the sheet shows
_drawn_look = "now"  # the look `_sheet_row` draws; `sheet` sets it for the time of its drawing


@contextlib.contextmanager
def _paper_drawing(root):
    """Draw the paper look with `root` standing in for the home art folder. Band art asks `artpack.pack_for` for
    folders it names itself, the home one among them, so `artpack.preview` alone does not reach it."""
    global _drawn_look
    from timemachine.ui import artpack

    real = artpack.pack_for
    home = os.path.expanduser(os.path.join("~", ".gizzstream", "art"))

    def pack_for(collection, roots=None):
        if roots is not None:
            roots = tuple(root if folder == home else folder for folder in roots)
        return real(collection, roots)

    artpack.pack_for, _drawn_look = pack_for, "paper"
    try:
        yield
    finally:
        artpack.pack_for, _drawn_look = real, "now"


def _paper_row(band):
    """The paper look's two tiles of one band: Band art, then the icon that bounces."""
    from timemachine.ui import theme
    from timemachine.ui.papermoon import core, night, program

    date = SHEET_DATES.get(band, SHEET_DATE)
    stage = night.Night(night.View(band=theme.band(band)[0], code=band, date=date))
    return [core.panel(program.make(kind, stage).draw(PAPER_SECOND)) for kind in ("art", "bounce")]


def _sheet_row(band):
    """The tiles of one band. Paper look: see `_paper_row`. Today's look: its stencils and sprites over its
    scenes, then the scenes made of its own art."""
    if _drawn_look == "paper":
        return _paper_row(band)
    from timemachine.ui import artpack, overlay, scenes, screens, theme, viz

    date = SHEET_DATES.get(band, SHEET_DATE)
    colors = theme.show_colors(band, date)
    names = scenes.band_scenes(band)
    art = overlay.prepare(artpack.pack_for(band))

    def tile(name, over, t):
        return viz.to_panel(screens.scene_frame(viz.make_scene(name, band, date, colors), t, over))

    tiles = []
    for stencil in (art.stencils if art else ()):
        fits = [n for n in names if (n in overlay.SHIFT or n in overlay.GLOW)
                and (not stencil["scenes"] or n in stencil["scenes"])]
        for name in fits[:2]:
            over = overlay.Overlay(art, name, band, date)
            over.stencils = [stencil]  # this stencil alone, so every one of them gets a tile
            tiles.append(tile(name, over, 24.0))
    for sprite in (art.sprites if art else ()):
        name = next((n for n in names if n not in overlay.BARE and (not sprite["scenes"] or n in sprite["scenes"])),
                    "swirl")
        over = overlay.Overlay(art, name, band, date)
        over.sprites = [sprite]
        tiles.append(tile(name, over, 62.0))
    tiles = tiles[:6]
    for name in (n for n in names if n in overlay.BARE):  # scenes drawn from the band's art need no overlay
        t = viz.make_scene(name, band, date, colors).hits[0][0] + 0.45 if name == "dvd" else 5.0
        tiles.append(tile(name, None, t))
    return tiles


def sheet(root, out_path, look="paper"):
    """Write a PNG of how the art of each band looks on the panel: in the paper look its Band art and bouncing
    icon, in today's look (`look="now"`) every stencil and sprite. Reads `root`, then the built-in art, and never
    the art folder or the ui.json of whoever runs it. Returns the exit code."""
    from PIL import Image

    from timemachine.ui import artpack, viz

    root = os.path.expanduser(root)
    bands = band_folders(root)
    if not bands:
        print(f"no band folder with a pack.json in {root}")
        return 1
    drawing = _paper_drawing(root) if look == "paper" else contextlib.nullcontext()
    with artpack.preview(root), drawing:  # both reset on the way out, so a failure cannot leave `root` being read
        rows = [_sheet_row(band) for band in bands]
    width = max(len(row) for row in rows)
    im = Image.new("RGB", (width * (viz.W + GAP), len(rows) * (viz.H + GAP)), (24, 24, 28))
    for j, row in enumerate(rows):
        for i, tile in enumerate(row):
            im.paste(tile, (i * (viz.W + GAP) + GAP // 2, j * (viz.H + GAP) + GAP // 2))
    out_path = os.path.expanduser(out_path)
    try:
        im.resize((im.width * 2, im.height * 2), Image.NEAREST).save(out_path)
    except OSError as error:
        return _cannot_write(error)
    print(f"wrote {out_path}")
    return 0


# ---------------------------------------------------------------- copying to the box
def _host(text):
    """user@name, each part letters, digits, dot, underscore or dash, none starting with a dash: it can never
    be read by ssh or rsync as an option."""
    user, at, name = text.partition("@")
    if not (at and all(p and not p.startswith("-") and all(c.isascii() and (c.isalnum() or c in "._-") for c in p)
                       for p in (user, name))):
        raise argparse.ArgumentTypeError(f"not a user@host: {text}")
    return text


def _call(run, argv):
    """Print the command, then run it. Returns its exit code, or None (after one plain line) when the program is
    not installed."""
    print("$ " + shlex.join(argv))
    try:
        return run(argv).returncode
    except FileNotFoundError:
        print(f"{argv[0]} not found")
        return None


def push(root, host, run, dry_run=False):
    """Check the folder, copy it to the box's art folder, restart the box's screen. Returns the exit code."""
    root = os.path.expanduser(root)
    if not band_folders(root):
        print(f"no band folder with a pack.json in {root}; nothing pushed")
        return 1
    if check(root) != 0:
        print("check found problems; nothing pushed")
        return 1
    src = os.path.join(os.path.abspath(root), "")  # absolute, so rsync can never read it as host:path
    # --delete only ever names .gizzstream/art/: .gizzstream/ also holds ui.json and the updater's files
    copy = ["rsync", "-av", "--delete"] + (["-n"] if dry_run else []) + [src, f"{host}:.gizzstream/art/"]
    restart = ["ssh", host, "sudo", "-n", "systemctl", "restart", "--no-block", "timemachine.service"]
    code = _call(run, copy)
    if code != 0:
        if code is not None:
            print(f"rsync failed (exit {code}); the box was not restarted")
        return 1
    if dry_run:
        print("dry run: nothing copied, the box was not restarted")
        return 0
    code = _call(run, restart)
    if code != 0:
        if code is not None:
            print("The box did not restart: use Menu > Restart on the box.")
        return 1
    print("pushed; the box is restarting")
    return 0


# ---------------------------------------------------------------- command line
def build_parser():
    parser = argparse.ArgumentParser(
        prog="art_pack.py", description="Put your own band art on a gizz box.", epilog=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", metavar="command")
    adder = commands.add_parser("add", help="take a picture into a band's folder")
    adder.add_argument("root", help="your art folder, for example ~/gizz-art")
    adder.add_argument("collection", help="the band folder name, for example GratefulDead")
    adder.add_argument("image")
    adder.add_argument("words", nargs="*", metavar="stencil|sprite|<frames>|dark")
    checker = commands.add_parser("check", help="list what each band folder holds and what is wrong")
    checker.add_argument("root")
    sheeter = commands.add_parser("sheet", help="draw a picture of how the art will look on the panel")
    sheeter.add_argument("root")
    sheeter.add_argument("out", help="the PNG to write, for example ~/Desktop/sheet.png")
    sheeter.add_argument("--look", choices=("now", "paper"), default="paper",
                         help="which look to draw: paper (the default) or now, today's")
    pusher = commands.add_parser("push", help="check, copy to the box and restart its screen")
    pusher.add_argument("root")
    pusher.add_argument("host", type=_host, help="USER@BOX")
    pusher.add_argument("--dry-run", action="store_true", help="show what would be copied; copy and restart nothing")
    return parser


def _add_words(parser, words):
    """(kind, frames, lines) from the words after the picture; anything else is a usage error."""
    kind, frames, lines = "both", 1, "black"
    for word in words:
        if word in KINDS:
            kind = word
        elif word == "dark":
            lines = "dark"
        elif word.isdigit() and int(word) >= 1:
            frames = int(word)
        else:
            parser.error(f"not understood after the picture: {word}")
    return kind, frames, lines


def main(argv=None, run=subprocess.run):
    """Returns the exit code: 0 done, 1 refused or failed, 2 bad command line. `run` starts rsync and ssh."""
    logger = logging.getLogger(ARTPACK_LOGGER)
    before = logger.level
    logger.setLevel(logging.ERROR)  # the reader's problems are printed by `check`; the log would say them twice
    try:
        parser = build_parser()
        try:
            args = parser.parse_args(argv)
            if args.command == "add":
                kind, frames, lines = _add_words(parser, args.words)
        except SystemExit as stop:
            return stop.code
        if args.command == "add":
            return add(args.root, args.collection, args.image, kind, frames, lines)
        if args.command == "check":
            return check(args.root)
        if args.command == "sheet":
            return sheet(args.root, args.out, args.look)
        if args.command == "push":
            return push(args.root, args.host, run, args.dry_run)
        parser.print_help()
        return 0
    finally:
        logger.setLevel(before)


if __name__ == "__main__":
    sys.exit(main())
