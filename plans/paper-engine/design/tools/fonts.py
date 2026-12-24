"""How the six font files were made, for whoever has to add a letter. Needs fonttools and skia-pathops, on a computer and never on the box.

    python3 tools/fonts.py FOLDER       FOLDER holds the originals from Google Fonts

What is done to each, and why it matters on a Pi: overlapping outlines are merged and their flag is cleared, because FreeType draws a letter
with that flag 16 times over; hinting is taken out, because every line is drawn 8 times too large and averaged down; and ten bytes of `prep`
that do nothing stay in, so that FreeType does not hint the letters by itself. New words draw 2 to 10 times faster than with the originals.
"""

import os
import sys

from fontTools import subset
from fontTools.ttLib import newTable, TTFont
from fontTools.ttLib.removeOverlaps import removeOverlaps
from fontTools.ttLib.tables.ttProgram import Program
from fontTools.varLib import instancer

LETTERS = [*range(0x20, 0x7F), *range(0xA0, 0x180), 0x2013, 0x2014, 0x2018, 0x2019, 0x201C, 0x201D, 0x2022, 0x2026]
NOTE = "Made from Londrina Solid by Marcelo Magalhaes: Latin letters only, overlaps merged, hinting removed. Renamed, because the name Londrina Solid is reserved."
# file, original, axes, family, style, note
JOBS = [
    ("PaperMoonCut-Black.ttf", "LondrinaSolid-Black.ttf", None, "Paper Moon Cut", "Black", NOTE),
    ("PaperMoonCut-Regular.ttf", "LondrinaSolid-Regular.ttf", None, "Paper Moon Cut", "Regular", NOTE),
    ("SofiaSansCondensed-Bold.ttf", "SofiaSansCondensed[wght].ttf", {"wght": 700}, "Sofia Sans Condensed", "Bold", ""),
    ("SofiaSansCondensed-850.ttf", "SofiaSansCondensed[wght].ttf", {"wght": 850}, "Sofia Sans Condensed", "850", ""),
    ("SpecialGothicExpandedOne.ttf", "SpecialGothicExpandedOne-Regular.ttf", None, "Special Gothic Expanded One", "Regular", ""),
    ("SpecialGothicCondensedOne.ttf", "SpecialGothicCondensedOne-Regular.ttf", None, "Special Gothic Condensed One", "Regular", ""),
]


def cut(font):
    """Only the letters the design uses, with their kerning."""
    o = subset.Options()
    o.layout_features, o.hinting, o.name_IDs, o.notdef_outline = ["kern", "liga", "mark", "ccmp"], False, ["*"], True
    s = subset.Subsetter(o)
    s.populate(unicodes=LETTERS)
    s.subset(font)
    return font


def lighten(font):
    removeOverlaps(font, removeHinting=True)
    glyf = font["glyf"]
    for name in font.getGlyphOrder():
        g = glyf[name]
        if g.isComposite():
            for c in g.components:
                c.flags &= ~(0x0400 | 0x0100)  # "these overlap", "instructions follow"
        elif g.numberOfContours > 0:
            g.flags[0] &= ~0x40  # "these overlap"
        if hasattr(g, "program"):
            g.program = Program()
            g.program.fromBytecode(b"")
    for table in ("fpgm", "prep", "cvt ", "hdmx", "VDMX", "LTSH", "DSIG"):
        if table in font:
            del font[table]
    prep = newTable("prep")
    prep.program = Program()
    prep.program.fromBytecode(b"\xb8\x01\xff\x85\xb0\x04\x8d\xb0\x00\x21")  # 7 bytes or fewer would count as none
    font["prep"] = prep
    font["maxp"].maxSizeOfInstructions = 0
    return font


def name(font, family, style, note):
    table, plain, full = font["name"], style in ("Regular", "Bold"), f"{family} {style}"
    for r in list(table.names):
        if r.nameID in (1, 2, 3, 4, 6, 10, 16, 17, 21, 22, 25):
            table.removeNames(nameID=r.nameID)
    texts = {
        1: family if plain else full,
        2: style if plain else "Regular",
        3: "1.0;" + full,
        4: full,
        6: full.replace(" ", "") if style == "850" else family.replace(" ", "") + "-" + style,
    }
    if not plain:
        texts.update({16: family, 17: style})
    if note:
        texts[10] = note
    for i, t in texts.items():
        table.setName(t, i, 3, 1, 0x409)
    return font


if __name__ == "__main__":
    out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fonts")
    for file, original, axes, family, style, note in JOBS:
        f = TTFont(os.path.join(sys.argv[1], original))
        f = instancer.instantiateVariableFont(f, axes) if axes else f
        name(lighten(cut(f)), family, style, note).save(os.path.join(out, file))
        print(file, os.path.getsize(os.path.join(out, file)) // 1024, "KB")
