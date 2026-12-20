"""Colors, bands, date format and fonts of the redesigned UI.

Band colors come from a table; any other collection gets a stable color derived from its name.
A mapping of overrides, keyed by collection, can replace the name, accent, palette, scenes and years
of a band, field by field. Fields left out, None or empty keep their normal value.
"""
import os
import threading

from PIL import ImageFont

from timemachine.ui.viz import seed

BLACK = (0, 0, 0)
INK = (255, 255, 255)  # primary text
MUTE = (178, 178, 192)  # secondary text
FAINT = (92, 92, 108)  # tertiary, empty outlines
OFF = (46, 46, 58)  # empty bars, dots, progress track
AMBER = (255, 190, 40)  # "what you're turning / attention"

# Found from this file's own path, so the fonts load wherever the package is installed.
FONTS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fonts")

class _FontCache(threading.local):
    """Fonts per thread: the prebuild thread and the renderer would otherwise share FreeType faces, which Pillow
    does not promise are safe across threads. It acts as a dict of the calling thread (empty means falsy)."""

    def __init__(self):
        self.fonts = {}

    def __contains__(self, key):
        return key in self.fonts

    def __getitem__(self, key):
        return self.fonts[key]

    def __setitem__(self, key, value):
        self.fonts[key] = value

    def __len__(self):
        return len(self.fonts)


_fonts = _FontCache()


def _font(file, size):
    """One Pillow font object per (file, size) and thread. A missing file raises OSError; there is no fallback."""
    key = (file, size)
    if key not in _fonts:
        _fonts[key] = ImageFont.truetype(os.path.join(FONTS_DIR, file), size)
    return _fonts[key]


def DISPLAY(size):
    """League Gothic at `size`, for big dates and years."""
    return _font("LeagueGothic-Regular.ttf", size)


def TEXT(size, weight="SemiBold"):
    """Inter at `size`; weight is Bold, SemiBold or Medium."""
    return _font(f"Inter-{weight}.otf", size)


def LABEL():
    """The small bold label font."""
    return TEXT(11, "Bold")


MON = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()


def fmt_date(m, d, y):
    """Month, day, year as "MAY 8 1977"."""
    return f"{MON[m - 1]} {d} {y}"


BANDS = {
    # collection: short name, accent, record palette (4 colors), year range
    "GratefulDead": (
        "Grateful Dead",
        (255, 64, 84),
        [(235, 35, 60), (255, 236, 214), (40, 90, 235), (14, 16, 70)],
        (1965, 1995),
    ),
    "DeadAndCompany": (
        "Dead & Co",
        (70, 215, 120),
        [(60, 200, 110), (255, 220, 120), (30, 70, 170), (8, 24, 30)],
        (2015, 2026),
    ),
    "JoeRussosAlmostDead": (
        "JRAD",
        (60, 220, 200),
        [(60, 220, 200), (250, 250, 240), (240, 80, 120), (10, 30, 50)],
        (2013, 2026),
    ),
    "DarkStarOrchestra": (
        "DSO",
        (160, 130, 255),
        [(150, 120, 255), (255, 170, 60), (30, 30, 120), (8, 8, 30)],
        (1997, 2026),
    ),
    "KingGizzardAndTheLizardWizard": (
        "King Gizzard",
        (196, 255, 40),
        [(196, 255, 30), (255, 110, 0), (130, 20, 210), (14, 8, 40)],
        (2010, 2026),
    ),
    "BillyStrings": (
        "Billy Strings",
        (242, 84, 48),
        [(214, 44, 40), (236, 176, 44), (40, 130, 112), (22, 16, 20)],
        (2012, 2026),
    ),
    "WidespreadPanic": (
        "Widespread Panic",
        # Red-orange, so the accent stays clear of AMBER, which means "what you're turning".
        (255, 104, 40),
        [(255, 150, 30), (204, 62, 28), (250, 225, 180), (6, 44, 54)],
        (1986, 2026),
    ),
    "Phish": (
        "Phish",
        (60, 160, 255),
        [(40, 150, 255), (255, 60, 60), (250, 250, 250), (8, 20, 60)],
        (1983, 2026),
    ),
}
NEUTRAL = [(255, 190, 40), (244, 244, 236), (96, 96, 120), (18, 18, 26)]  # boot, "All bands"

# Palettes by era for the bands whose look changed over the years: (first year, four colors), in year order.
# A show takes the last row whose first year is not after its own. Accents never change by era.
ERAS = {
    "GratefulDead": [
        (1965, [(255, 120, 20), (235, 40, 150), (120, 215, 60), (40, 10, 70)]),
        (1972, [(235, 35, 60), (255, 236, 214), (40, 90, 235), (14, 16, 70)]),
        (1980, [(255, 70, 60), (255, 205, 40), (30, 190, 160), (60, 30, 140)]),
    ],
    "KingGizzardAndTheLizardWizard": [
        (2010, [(240, 190, 40), (40, 160, 150), (200, 70, 40), (40, 20, 30)]),
        (2016, [(255, 60, 20), (255, 215, 0), (150, 20, 60), (16, 6, 10)]),
        (2017, [(255, 225, 30), (60, 190, 90), (40, 130, 255), (20, 30, 60)]),
        (2019, [(255, 110, 20), (190, 255, 40), (96, 120, 30), (18, 12, 10)]),
        (2021, [(255, 90, 200), (255, 220, 60), (70, 220, 235), (50, 20, 90)]),
        (2022, [(196, 255, 30), (255, 110, 0), (130, 20, 210), (14, 8, 40)]),
        (2023, [(255, 80, 0), (255, 200, 40), (150, 30, 200), (24, 6, 30)]),
        (2024, [(60, 170, 255), (255, 215, 60), (235, 60, 40), (16, 30, 70)]),
    ],
}


def _hsv(h, s, v):
    """Hue, saturation and value (0..1) to an RGB tuple, rounded with Python's round."""
    i = int(h * 6) % 6
    f = h * 6 - int(h * 6)
    p = v * (1 - s)
    q = v * (1 - s * f)
    t = v * (1 - s * (1 - f))
    r, g, b = [(v, t, p), (q, v, p), (p, v, t), (p, q, v), (t, p, v), (v, p, q)][i]
    return (round(r * 255), round(g * 255), round(b * 255))


_overrides = None


def set_overrides(mapping):
    """Set the overrides that band() and year_range() use when they are given none. None clears them, which
    gives the built-in values again. Meant to be called once at start, before anything is drawn: pictures
    already made (records' art cache) are not redone."""
    global _overrides
    _overrides = mapping


def overrides():
    """The overrides set by set_overrides, or None."""
    return _overrides


_listed = None


def set_listed(mapping):
    """Names and year ranges of the shipped artist list, as {id: (name or None, years or None)}; years may end in
    None for a band still playing. They sit below the overrides and BANDS and above the derived name. None clears
    them. The caller reads the file: this module reads none (D-640)."""
    global _listed
    _listed = mapping


def _listed_value(collection, index):
    """The listed name (0) or years (1) of a collection, or None."""
    return (_listed or {}).get(collection, (None, None))[index]


def _override(overrides, collection, field):
    """The override value for a band's field, or None when it is missing, None or empty. With overrides=None
    the ones set by set_overrides are used."""
    if overrides is None:
        overrides = _overrides
    value = (overrides or {}).get(collection, {}).get(field)
    if value is None or len(value) == 0:
        return None
    return value


def _colors(value):
    """A list of colors given as lists, as a list of tuples."""
    return [tuple(c) for c in value]


def band(collection, overrides=None):
    """Short name, accent, palette for any collection. Unknown bands get a stable color derived
    from the collection name (GZ-D-007). An override field wins over the table and over the derived value."""
    if collection in BANDS:
        name, acc, pal, _ = BANDS[collection]
    else:
        h = (seed(collection) % 360) / 360.0
        if 0.10 < h < 0.16:
            h += 0.08  # keep clear of AMBER
        acc = _hsv(h, 0.70, 1.0)
        pal = [
            _hsv(h, 0.80, 0.95),
            _hsv((h + 0.5) % 1, 0.55, 1.0),
            _hsv((h + 0.25) % 1, 0.75, 0.75),
            _hsv(h, 0.6, 0.18),
        ]
        name = _listed_value(collection, 0) or "".join(" " + c if c.isupper() and i else c for i, c in enumerate(collection))
    over_name = _override(overrides, collection, "name")
    over_accent = _override(overrides, collection, "accent")
    over_palette = _override(overrides, collection, "palette")
    if over_name is not None:
        name = over_name
    if over_accent is not None:
        acc = tuple(over_accent)
    if over_palette is not None:
        pal = _colors(over_palette)
    return name, acc, pal


def show_colors(collection, date, overrides=None):
    """The four colors of one show, as tuples. First match wins: an override palette, an override `eras` table,
    ERAS, the band's palette. `date` is (month, day, year); no year, or one before the first era, gives the band's
    palette. With overrides=None the ones set by set_overrides are used, as in band()."""
    if _override(overrides, collection, "palette") is None:
        rows = _override(overrides, collection, "eras") or ERAS.get(collection)
        year = date[2] if len(date) > 2 else 0
        colors = None
        for first, row in rows or ():
            if first <= year:
                colors = row
        if year and colors is not None:
            return [tuple(c) for c in colors]
    return band(collection, overrides)[2]


def year_range(collection, overrides=None):
    """(first, last) year of a band, or None for an unknown band with no override. A listed band gives its list's
    range, whose last year is None while the band still plays."""
    years = _override(overrides, collection, "years")
    if years is not None:
        return tuple(years)
    if collection in BANDS:
        return BANDS[collection][3]
    listed = _listed_value(collection, 1)
    return tuple(listed) if listed is not None else None
