#!/usr/bin/env python3
"""Render every screen and strip of timemachine.ui.screens, compare each with its reference picture, and show the result.

    python tools/render_screens.py                              write the pictures to ./ui-renders/
    python tools/render_screens.py --out DIR                    write them to DIR (never inside test/)
    python tools/render_screens.py --update-references          rewrite the references that fail the comparison
    python tools/render_screens.py --update-references NAME ... rewrite the named ones that differ at all

It runs from any folder and deletes nothing. It exits 0 also when it finds differences: it is a viewer, and the tests
are the judge. The samples, the limits and the comparison are those of test/ui_samples.py, which the tests use too.
Look at DIR/diff/<name>.png before updating a reference.
"""
import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEST_DIR = ROOT / "test"
SCALE = 3  # the contact sheet shows every screen at this multiple
BRIGHTER = 8  # the difference image shows differences this many times brighter


def parse(argv):
    parser = argparse.ArgumentParser(description="Render, compare and update the reference pictures of the screens.")
    parser.add_argument("--out", default="ui-renders", help="folder for the pictures (default ./ui-renders/)")
    parser.add_argument("--update-references", nargs="*", default=None, metavar="NAME",
                        help="rewrite references; with no names only those that fail, with names those that differ")
    return parser.parse_args(argv)


def inside_test_folder(out):
    """True when `out` is the repo's test folder or below it, through links and "..".

    The comparison uses the resolved path and, for every folder that exists, the file system's own idea of
    sameness, so a link or a different spelling of the case on a Mac cannot get round it.
    """
    real = TEST_DIR.resolve()
    out = Path(out).expanduser().resolve()
    return any(p == real or (p.exists() and os.path.samefile(p, real)) for p in (out, *out.parents))


def load_reference(path):
    """The reference as RGB, or None when the file is missing or unreadable (which counts as failing)."""
    from PIL import Image
    try:
        with Image.open(path) as found:
            return found.convert("RGB")
    except OSError:
        return None


def differs(reference, picture):
    """True unless the reference exists, has the picture's size and equals it in every pixel."""
    import numpy as np
    return reference is None or reference.size != picture.size or not np.array_equal(
        np.asarray(reference), np.asarray(picture))


def difference_image(reference, picture):
    """Reference, new and the difference made brighter, side by side. A missing or wrong-size reference shows black."""
    import numpy as np
    from PIL import Image
    shown = reference if reference is not None and reference.size == picture.size else Image.new("RGB", picture.size)
    delta = np.abs(np.asarray(shown, np.int16) - np.asarray(picture, np.int16)) * BRIGHTER
    sheet = Image.new("RGB", (picture.width * 3, picture.height))
    for i, part in enumerate((shown, picture, Image.fromarray(np.clip(delta, 0, 255).astype(np.uint8)))):
        sheet.paste(part, (i * picture.width, 0))
    return sheet


def contact_sheet(tiles, columns=6, gap=12, label=16):
    """Every screen at SCALE times, nearest neighbour, with its name above it."""
    from PIL import Image, ImageDraw, ImageFont
    cell_w = max((p.width for _, p in tiles), default=160) * SCALE
    cell_h = max((p.height for _, p in tiles), default=128) * SCALE
    columns = max(1, min(columns, len(tiles)))
    rows = max(1, -(-len(tiles) // columns))
    sheet = Image.new("RGB", (gap + columns * (cell_w + gap), gap + rows * (label + cell_h + gap)), (24, 24, 24))
    draw, font = ImageDraw.Draw(sheet), ImageFont.load_default(size=11)
    for i, (name, picture) in enumerate(tiles):
        x, y = gap + i % columns * (cell_w + gap), gap + i // columns * (label + cell_h + gap)
        draw.text((x, y), name, fill=(225, 225, 225), font=font)
        sheet.paste(picture.resize((picture.width * SCALE, picture.height * SCALE), Image.NEAREST), (x, y + label))
    return sheet


def pictures(samples, records):
    """Yield (name, folder, file name, picture, frames) for each screen, then each strip.

    The art cache is emptied before each, as the tests do: its key leaves out the palette.
    """
    for name in samples.SCREENS:
        records.clear_art()
        yield name, "screens", f"{name}.png", samples.render_screen(name), None
    for name in samples.STRIPS:
        records.clear_art()
        frames = samples.strip_frames(name)
        yield name, "anim", f"{name}-strip.png", samples.stack(frames), frames


def save(picture, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    picture.save(path)


def main(argv=None, references=None):
    """Run the tool and return the exit code. `references` is for the tests: a copy of test/reference/ui."""
    args = parse(argv)
    out = Path(args.out)
    # Before anything is imported or written. It always looks at the repo's real test folder, never at `references`.
    if inside_test_folder(out):
        print(f"Refusing --out {args.out}: it is in the test folder, which holds the references.", file=sys.stderr)
        return 2
    # The repo root goes first so that the tool finds the package from any folder, in a plain clone.
    sys.path.insert(0, str(ROOT))
    from timemachine.ui import records
    from test import ui_samples as samples

    names = args.update_references  # None: no flag. []: the flag alone. Else the named references.
    unknown = [n for n in names or [] if n not in samples.SCREENS and n not in samples.STRIPS]
    if unknown:
        print(f"Unknown name: {', '.join(unknown)}. Nothing was written.", file=sys.stderr)
        return 2
    problem = samples.raqm_problem()
    if problem and names is not None:
        print(f"Refusing --update-references: {problem}", file=sys.stderr)
        return 2
    if problem:
        print(problem)
    refs = Path(references) if references is not None else samples.REFERENCES

    tiles, failed, total = [], 0, 0
    for name, folder, filename, picture, frames in pictures(samples, records):
        reference = load_reference(refs / folder / filename)
        if reference is None:
            found = samples.Difference(255.0, picture.width * picture.height)
        elif frames is not None:
            found = samples.compare_strip(reference, frames)
        else:
            found = samples.compare(reference, picture)
        save(picture, out / folder / filename)
        if frames is None:
            tiles.append((name, picture))
        changed = differs(reference, picture)
        if changed:
            save(difference_image(reference, picture), out / "diff" / f"{name}.png")
        updated = changed and (not found.ok if names == [] else names is not None and name in names)
        if updated:
            save(picture, refs / folder / filename)
        total, failed = total + 1, failed + (not found.ok)
        where = "" if found.frame is None else f"  worst frame {found.frame}"
        print(f"{name:<26} mean {found.mean:7.3f}  different pixels {found.pixels:5d}{where}"
              f"{'  FAIL' if not found.ok else ''}{'  UPDATED' if updated else ''}")
    save(contact_sheet(tiles), out / "contact-sheet.png")
    print(f"{total} pictures, {failed} fail. Written to {out.resolve()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
