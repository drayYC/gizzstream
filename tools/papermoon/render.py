"""Draws the reference pictures: every state, every animation, at 160x128 in the panel's own colors.

    python3 tools/papermoon/render.py                    writes test/reference/papermoon/screens and .../anim
    python3 tools/papermoon/render.py --out DIR          writes them somewhere else
    python3 tools/papermoon/render.py --compare          draws everything again and compares it with what is there
    python3 tools/papermoon/render.py --sheet DIR        contact sheets at three times the size, to look at

With the app importable (PYTHONPATH=~/gizzstream) two scenes are also drawn with the art packs that come with it. An owner's own art, in
~/.gizzstream/art/, never gets into these pictures.

The comparison has the limits of the app's own tests (test/ui_samples.py): the mean difference of every channel under 2 of 255, and
fewer than 10 pixels that differ by more than 24.
"""

import argparse
import atexit
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [p for p in (os.path.dirname(os.path.dirname(HERE)), HERE) if p not in sys.path]
os.environ["HOME"] = tempfile.mkdtemp(prefix="no-owner-")  # reference pictures are public: nobody's own art belongs in them
atexit.register(shutil.rmtree, os.environ["HOME"], ignore_errors=True)
import numpy as np  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

import samples  # noqa: E402
from timemachine.ui.papermoon.core import H, W, panel  # noqa: E402
from timemachine.ui.papermoon.letters import font  # noqa: E402
from strips import strips  # noqa: E402

REFERENCE = os.path.join(os.path.dirname(os.path.dirname(HERE)), "test", "reference", "papermoon")


def everything():
    """(folder, name, what it is, a function that gives its pictures)."""
    for name, (what, draw) in {**samples.screens(), **samples.more()}.items():
        yield "screens", name, what, lambda draw=draw: [draw()]
    for name, (what, moments, draw) in strips().items():
        yield "anim", name, what, draw


def stacked(pictures):
    im = Image.new("RGB", (W, H * len(pictures)))
    for i, p in enumerate(pictures):
        im.paste(panel(p), (0, i * H))
    return im


def difference(a, b):
    """(largest mean difference of a channel, pixels that are clearly different) for the worst 128 rows of two pictures of one size."""
    d = np.abs(np.asarray(a.convert("RGB"), np.int16) - np.asarray(b.convert("RGB"), np.int16))
    parts = d.reshape(-1, H, W, 3)
    return max(float(p.mean((0, 1)).max()) for p in parts), max(int((p.max(2) > 24).sum()) for p in parts)


def sheet(cells, cols, scale=3):
    """[(text, picture)] -> one picture with every cell enlarged and named."""
    f = font("SofiaSansCondensed-Bold.ttf", 22)
    w, h = W * scale + 12, H * scale + 34
    out = Image.new("RGB", (cols * w + 12, -(-len(cells) // cols) * h + 12), (34, 34, 38))
    d = ImageDraw.Draw(out)
    for i, (text, im) in enumerate(cells):
        x, y = 12 + i % cols * w, 12 + i // cols * h
        out.paste(im.resize((W * scale, H * scale), Image.NEAREST), (x, y))
        d.text((x, y + H * scale + 4), text, font=f, fill=(225, 225, 230))
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", default=REFERENCE)
    p.add_argument("--compare", action="store_true")
    p.add_argument("--sheet", default="")
    p.add_argument("only", nargs="*", help="names, or the start of names")
    a = p.parse_args()
    bad, n, skipped, cells = [], 0, 0, {"screens": [], "anim": []}
    for folder, name, what, draw in everything():
        if a.only and not name.startswith(tuple(a.only)):
            continue
        path = os.path.join(a.out, folder, name + ".png")
        if a.compare and folder == "anim" and not os.path.exists(path):  # only some strips have a reference
            skipped += 1
            continue
        im, n = stacked(draw()), n + 1
        if a.compare:
            if not os.path.exists(path):
                bad.append(f"{name}: there is no reference of that name")
                continue
            ref = Image.open(path)
            mean, pixels = difference(ref, im) if ref.size == im.size else (255, W * H)
            if mean >= 2 or pixels >= 10:
                bad.append(f"{name}: mean {mean:.2f}, {pixels} pixels")
        elif a.sheet:
            for i in range(im.height // H):
                cells[folder].append((name if im.height == H else f"{name} {i + 1}", im.crop((0, i * H, W, (i + 1) * H))))
        else:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            im.save(path, compress_level=9)
    if a.sheet:
        os.makedirs(a.sheet, exist_ok=True)
        for folder, c in cells.items():
            for i in range(0, len(c), 24):
                sheet(c[i : i + 24], 6).save(os.path.join(a.sheet, f"{folder}-{i // 24 + 1:02d}.png"))
    print(f"{n} {'compared, ' + str(len(bad)) + ' differ' if a.compare else 'drawn'}")
    if a.compare:
        print(f"{skipped} strips without a reference skipped")
    for b in bad:
        print("  ", b)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
