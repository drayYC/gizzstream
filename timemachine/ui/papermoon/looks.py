"""Colors and records. A band has a family of gels, one for each decade, and a family of records; the show's own date picks one.
A gel is seven colors, from the lamp to the front sheet."""

import functools

import numpy as np

from .core import from_lab, hue_of, lch, ramp, Rand, seed, to_lab

# ------------------------------------------------------------------ gels: seven stops, lamp to front sheet
GELS = {
    "dead70": [(255, 240, 214), (255, 186, 120), (240, 84, 72), (150, 40, 110), (58, 28, 104), (20, 14, 54), (8, 7, 24)],
    "flightless": [(255, 250, 214), (255, 222, 80), (246, 116, 48), (186, 36, 78), (52, 50, 160), (18, 26, 86), (6, 8, 30)],
    "frost": [(250, 253, 255), (156, 222, 255), (62, 150, 255), (66, 66, 220), (72, 22, 140), (26, 12, 78), (7, 6, 30)],
    "ember": [(255, 244, 214), (255, 188, 84), (238, 98, 40), (150, 40, 54), (30, 70, 92), (8, 40, 60), (4, 12, 26)],
    "lagoon": [(246, 255, 214), (196, 236, 90), (40, 190, 140), (10, 116, 140), (22, 58, 120), (16, 22, 62), (6, 8, 26)],
}
# ------------------------------------------------------------------ a look for a band nobody has designed for
POOL = {
    "lagoon": GELS["lagoon"],
    "sorbet": [(255, 246, 226), (255, 206, 150), (255, 136, 126), (206, 66, 140), (92, 40, 140), (34, 20, 90), (10, 8, 34)],
    "harvest": [(255, 248, 210), (250, 214, 90), (230, 146, 34), (166, 70, 34), (90, 34, 60), (38, 18, 54), (12, 7, 26)],
    "northern": [(240, 255, 240), (140, 240, 190), (30, 190, 180), (20, 110, 170), (50, 50, 150), (28, 20, 90), (8, 7, 34)],
    "cherry": [(255, 240, 236), (255, 164, 160), (240, 62, 92), (160, 20, 90), (80, 14, 86), (34, 10, 60), (11, 5, 26)],
    "denim": [(252, 250, 240), (194, 218, 240), (104, 154, 222), (62, 82, 172), (62, 36, 122), (28, 18, 72), (8, 7, 28)],
    "moss": [(252, 252, 214), (216, 222, 100), (134, 174, 50), (46, 122, 74), (18, 76, 88), (14, 38, 64), (5, 12, 26)],
    "canyon": [(255, 242, 220), (255, 198, 130), (238, 120, 70), (172, 60, 72), (96, 34, 92), (40, 20, 76), (12, 8, 30)],
    "seaglass": [(248, 255, 250), (182, 240, 220), (92, 202, 202), (60, 132, 192), (90, 70, 172), (50, 26, 112), (14, 8, 40)],
    "marigold": [(255, 252, 220), (255, 226, 90), (255, 162, 40), (232, 80, 60), (142, 30, 102), (56, 18, 92), (14, 7, 36)],
    "orchid": [(255, 244, 252), (250, 192, 230), (222, 112, 210), (142, 60, 192), (66, 40, 152), (28, 22, 92), (8, 8, 34)],
    "tide": [(244, 255, 255), (152, 236, 240), (40, 182, 222), (20, 112, 192), (20, 60, 152), (14, 28, 92), (5, 9, 34)],
}
CUTS = (("round", "point"), ("gear", "wave"), ("point", "gear"), ("leaf", "wave"), ("wave", "point"), ("round", "gear"), ("leaf", "point"))


def turned(rgb, deg, light=0.0, chroma=1.0):
    """A color with its hue turned, at the same strength."""
    h, c, l = hue_of(rgb)
    return lch(min(0.98, max(0.05, l + light)), c * chroma, h + deg)


def look_of(code):
    """Colors and record of a band from nothing but its name: a gel from the pool, turned a little, and a record cut in the
    gel's own colors with one that stands across the wheel from it."""
    r = Rand(seed(code, "look511"))  # the one constant of the rule: it spreads the 18 undesigned bands furthest apart
    for _ in range(4):
        r.next()
    names = sorted(POOL)
    turn = r.u(-12, 12)
    gel = [turned(c, turn) for c in POOL[names[r.next() % len(names)]]]
    kinds, n = CUTS[r.next() % len(CUTS)], 5 + r.next() % 5
    across = (150, 180, 210, 120)[r.next() % 4]
    h, _, _ = hue_of(gel[2])
    pop, pop2 = lch(0.64, 0.20, h + across), lch(0.80, 0.15, h + across + 40)
    white = lch(0.96, 0.03, h + 40)
    deep = turned(gel[3], 0, -0.16)
    rings = [
        [deep, pop, white, gel[2], white, pop, white],
        [deep, gel[2], white, pop, pop2, white, pop],
        [deep, gel[3], pop2, white, pop, white, gel[2]],
    ][r.next() % 3]
    return gel, dict(n=n, kinds=kinds, colors=rings[:6] + [(255, 250, 232)])


G = dict(GELS)
G.update(
    dead60=[(255, 250, 206), (255, 212, 70), (250, 120, 60), (222, 34, 110), (112, 20, 132), (42, 12, 86), (12, 6, 34)],
    dead80=[(255, 240, 244), (255, 172, 190), (240, 72, 128), (146, 30, 146), (52, 36, 146), (20, 16, 82), (7, 6, 30)],
    dead90=[(250, 248, 255), (190, 206, 255), (112, 122, 246), (94, 50, 186), (68, 20, 118), (28, 12, 70), (9, 5, 28)],
    deadco=[(255, 246, 226), (255, 196, 116), (224, 92, 62), (122, 40, 88), (28, 50, 108), (12, 24, 66), (5, 8, 26)],
    jrad=[(252, 255, 224), (208, 234, 96), (80, 186, 110), (20, 110, 120), (48, 40, 128), (24, 16, 80), (7, 6, 30)],
    dso=[(242, 248, 255), (152, 200, 255), (72, 122, 238), (62, 50, 188), (60, 20, 118), (26, 10, 66), (8, 5, 26)],
    strings=[(255, 246, 220), (255, 206, 116), (238, 112, 54), (194, 42, 52), (90, 24, 70), (34, 14, 54), (10, 6, 24)],
)
RED, BLUE, CREAM, LAMP = (235, 35, 60), (40, 90, 235), (255, 236, 214), (255, 246, 228)
RWB = [
    [(120, 22, 60), RED, CREAM, BLUE, CREAM, RED, LAMP],
    [(24, 34, 120), BLUE, CREAM, RED, CREAM, BLUE, LAMP],
    [(120, 22, 60), RED, BLUE, CREAM, RED, CREAM, LAMP],
    [(24, 34, 120), CREAM, RED, CREAM, BLUE, CREAM, LAMP],
]
ROUND = (("round", "point"), ("round", "wave"), ("leaf", "point"), ("point", "round"))
GEAR = (("point", "gear"), ("gear", "wave"), ("point", "point"), ("gear", "gear"))
WAVE = (("round", "wave"), ("wave", "wave"), ("wave", "round"), ("leaf", "wave"))
GZ = [
    [(20, 40, 120), (60, 170, 255), (255, 222, 70), (235, 60, 40), (255, 222, 70), (60, 170, 255), LAMP],
    [(90, 20, 60), (235, 60, 40), (255, 222, 70), (40, 150, 90), (255, 222, 70), (235, 60, 40), LAMP],
    [(16, 70, 60), (40, 170, 100), (255, 222, 70), (60, 170, 255), CREAM, (235, 60, 40), LAMP],
]
PH = [
    [(30, 20, 110), (255, 70, 70), (250, 250, 250), (40, 150, 255), (250, 250, 250), (255, 70, 70), LAMP],
    [(24, 60, 140), (40, 150, 255), (255, 70, 70), (250, 250, 250), (40, 150, 255), (250, 250, 250), LAMP],
]
WP = [
    [(6, 44, 54), (204, 62, 28), (255, 170, 50), (250, 225, 180), (20, 110, 120), (255, 170, 50), LAMP],
    [(70, 24, 20), (20, 110, 120), (250, 225, 180), (204, 62, 28), (255, 170, 50), (250, 225, 180), LAMP],
]
BS = [
    [(70, 16, 30), (200, 40, 40), CREAM, (30, 110, 110), CREAM, (240, 170, 60), LAMP],
    [(10, 60, 66), (30, 120, 116), CREAM, (200, 40, 40), (240, 170, 60), CREAM, LAMP],
]
# band: ({decade: gel}, record colors, petal cuts, petals from, to)
DESIGNED = {
    "GratefulDead": ({1960: "dead60", 1970: "dead70", 1980: "dead80", 1990: "dead90"}, RWB, ROUND, 6, 10),
    "DeadAndCompany": ({2010: "deadco"}, RWB, ROUND, 7, 11),
    "JoeRussosAlmostDead": ({2010: "jrad"}, RWB, WAVE, 5, 9),
    "DarkStarOrchestra": ({2000: "dso"}, RWB, (("point", "round"), ("point", "point"), ("leaf", "point")), 7, 13),
    "KingGizzardAndTheLizardWizard": ({2010: "flightless"}, GZ, GEAR, 7, 10),
    "Phish": ({1990: "frost"}, PH, WAVE, 5, 9),
    "WidespreadPanic": ({1990: "ember"}, WP, (("leaf", "point"), ("leaf", "leaf"), ("round", "point")), 6, 9),
    "BillyStrings": ({2010: "strings"}, BS, (("leaf", "wave"), ("point", "leaf"), ("round", "leaf")), 5, 9),
}


# ------------------------------------------------------------------ colors an owner has chosen, in ~/.gizzstream/ui.json
OWN = {}  # {band: the entry of "bands" in ui.json}
# King Gizzard, a color set for each album era. These are the app's own (theme.ERAS), taken over as they are.
ALBUMS = {
    "KingGizzardAndTheLizardWizard": [
        (2010, [(240, 190, 40), (40, 160, 150), (200, 70, 40), (40, 20, 30)]),
        (2016, [(255, 60, 20), (255, 215, 0), (150, 20, 60), (16, 6, 10)]),
        (2017, [(255, 225, 30), (60, 190, 90), (40, 130, 255), (20, 30, 60)]),
        (2019, [(255, 110, 20), (190, 255, 40), (96, 120, 30), (18, 12, 10)]),
        (2021, [(255, 90, 200), (255, 220, 60), (70, 220, 235), (50, 20, 90)]),
        (2022, [(196, 255, 30), (255, 110, 0), (130, 20, 210), (14, 8, 40)]),
        (2023, [(255, 80, 0), (255, 200, 40), (150, 30, 200), (24, 6, 30)]),
        (2024, [(60, 170, 255), (255, 215, 60), (235, 60, 40), (16, 30, 70)]),
    ]
}
BY_ALBUM = True  # King Gizzard changes colors with each album era: Dray's choice. False: one gel for the band, "flightless"


def set_own(bands):
    """Meant to be called once at the start, like theme.set_overrides today: what has been drawn already is not drawn again."""
    OWN.clear()
    OWN.update(bands or {})


def gel_of(palette):
    """A gel from the four colors of an owner's `palette` or `eras`: the lightest nearest the lamp, the darkest at the front. The last three
    stops are kept as dark as in every other gel, because the date and the song stand on them."""
    by = sorted((hue_of(c) for c in palette), key=lambda q: -q[2])  # (hue, strength, lightness), light to dark
    strong = [q for q in by if q[1] > 0.05] or by  # a white or a gray has no hue worth keeping
    a, b, c = (strong * 3)[:3] if len(strong) < 3 else strong[:3]
    dark = by[-1]
    stop = lambda q, light, most=1.0: lch(light, min(q[1], most), q[0])
    return [
        stop(a, 0.97, 0.04),
        stop(a, max(0.80, min(0.90, a[2])), 0.16),
        stop(b, max(0.62, min(0.74, b[2])), 0.21),
        stop(c, max(0.42, min(0.54, c[2])), 0.19),
        stop(c, 0.33, 0.14),
        stop(dark, 0.21, 0.10),
        stop(dark, 0.125, 0.05),
    ]


def record_of(code, palette, gel, r):
    """And the record: the same four colors in the owner's order, light and dark taking turns. A band in DESIGNED keeps its own petals."""
    four = [tuple(float(x) for x in c) for c in palette]
    light = sorted(four, key=lambda c: -hue_of(c)[2])
    ring = [q for q in four if q != light[-1]] or four
    a, b, c = (ring * 3)[:3]
    order = ([gel[4], a, b, c, b, a, LAMP], [gel[4], b, a, c, a, b, LAMP], [gel[3], c, b, a, b, c, LAMP])[r.i(0, 3)]
    cuts, lo, hi = DESIGNED[code][2:] if code in DESIGNED else (CUTS, 6, 10)
    return dict(n=r.i(lo, hi), kinds=cuts[r.i(0, len(cuts))], colors=order)


def from_palette(code):
    """Are this band's colors made from four that an owner or an album gave? Then its gel runs through colors that are strangers to each other."""
    own = OWN.get(code) or {}
    return bool(own.get("gel") or own.get("palette") or own.get("eras")) or BY_ALBUM and code in ALBUMS


def own_look(code, date, r):
    own = OWN.get(code) or {}
    if own.get("gel"):
        gel = [tuple(float(x) for x in c) for c in own["gel"]]
        return gel, record_of(code, own.get("palette") or [gel[2], gel[1], gel[3], gel[5]], gel, r)
    rows = [colors for first, colors in own.get("eras") or (ALBUMS.get(code, ()) if BY_ALBUM else ()) if first <= date[2]]
    palette = own.get("palette") or (rows[-1] if rows else None)
    if palette:
        gel = gel_of(palette)
        return gel, record_of(code, palette, gel, r)
    return None


@functools.lru_cache(maxsize=96)
def _undesigned(code, dec):
    """look_of(), with the gel turned a little for the decade."""
    gel, ros = look_of(code)
    drift = max(-30, min(30, (dec - 2000) / 10 * 8))
    return [turned(c, drift) for c in gel] if drift else gel, ros


def look(code, date):
    """(gel of seven stops, rosette settings) for one show. Nothing here is chosen by hand for a band that isn't in DESIGNED."""
    r = Rand(seed(code, *date, "record"))
    for _ in range(4):
        r.next()
    own = own_look(code, date, r) if code in OWN or BY_ALBUM and code in ALBUMS else None
    if own:
        return own
    dec = date[2] // 10 * 10
    if code in DESIGNED:
        gels, colors, cuts, lo, hi = DESIGNED[code]
        gel = [tuple(c) for c in G[gels[min(gels, key=lambda d: abs(d - dec))]]]
        drift = 0 if dec in gels else (dec - min(gels, key=lambda d: abs(d - dec))) / 10 * 9  # a later decade turns the gel a little
        if drift:
            gel = [turned(c, max(-27, min(27, drift))) for c in gel]
        return gel, dict(n=r.i(lo, hi), kinds=cuts[r.i(0, len(cuts))], colors=colors[r.i(0, len(colors))])
    gel, ros = _undesigned(code, dec)
    c = ros["colors"]
    order = ([0, 1, 2, 3, 4, 5, 6], [0, 3, 2, 1, 4, 3, 6], [0, 2, 1, 4, 3, 2, 6])[r.i(0, 3)]
    return gel, dict(
        n=max(5, ros["n"] + r.i(-1, 2)),
        kinds=(ros["kinds"], ros["kinds"][::-1], CUTS[r.i(0, len(CUTS))])[r.i(0, 3)],
        colors=[c[k] for k in order],
    )


# ------------------------------------------------------------------ gels by decade, for the way back
DECADES = {
    1965: [(255, 246, 200), (255, 190, 50), (246, 90, 60), (196, 24, 120), (96, 12, 120), (38, 8, 78), (12, 5, 30)],
    1975: GELS["dead70"],
    1985: [(255, 236, 246), (255, 150, 200), (246, 60, 160), (130, 40, 200), (52, 30, 150), (22, 14, 78), (8, 6, 28)],
    1995: [(236, 255, 240), (130, 240, 200), (20, 180, 190), (16, 100, 180), (40, 40, 140), (22, 18, 74), (8, 6, 28)],
    2005: [(255, 250, 214), (250, 214, 80), (150, 200, 60), (20, 140, 110), (10, 80, 110), (12, 32, 70), (5, 8, 26)],
    2015: [(240, 255, 255), (120, 226, 255), (50, 140, 250), (90, 60, 220), (70, 20, 150), (30, 10, 78), (9, 5, 28)],
    2026: [(255, 244, 236), (255, 170, 130), (250, 80, 110), (180, 30, 150), (80, 20, 150), (30, 12, 80), (9, 5, 28)],
}
_decade_labs = {y: to_lab(ramp(c, 256)) for y, c in DECADES.items()}


def gel_of_year(y):
    ys = sorted(DECADES)
    y = min(max(y, ys[0]), ys[-1])
    for a, b in zip(ys, ys[1:]):
        if a <= y <= b:
            f = (y - a) / (b - a)
            return from_lab(_decade_labs[a] * (1 - f) + _decade_labs[b] * f).astype(np.float32)
