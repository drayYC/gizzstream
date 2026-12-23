"""Which scene, and when. Every scene of the full-screen art has its name here."""

import re

from . import gallery, liquid, road, rose, sea, shirt, works
from .core import Rand

SCENES = dict(
    rose=rose.Rose,
    art=gallery.BandArt,
    tiedye=shirt.Shirt,
    liquid=liquid.Liquid,
    dish=liquid.Dish,
    drive=road.Drive,
    sea=sea.Sea,
    works=works.Works,
    feathers=gallery.Feathers,
    scope=gallery.Scope,
    tunnel=gallery.Tunnel,
    kaleido=gallery.Kaleido,
    rays=gallery.Rays,
    donuts=gallery.Donuts,
    scales=gallery.Scales,
    bounce=gallery.Bounce,
)
NAMES = dict(
    rose="Paper rose",
    art="Band art",
    tiedye="Tie-dye",
    liquid="Poured paint",
    dish="Light-show dish",
    drive="The drive",
    sea="Paper sea",
    works="The works",
    feathers="Feathers",
    scope="Oscilloscope",
    tunnel="Paper tunnel",
    kaleido="Kaleidoscope",
    rays="Poster rays",
    donuts="Donuts",
    scales="Scales",
    bounce="Bouncing icon",
)
# Every show opens with one of the first two of its band's list, and a show of a band without a list with any of these.
GENERAL = ("rose", "tiedye", "liquid", "sea", "rays", "kaleido", "tunnel", "works", "scope", "drive", "feathers", "dish", "bounce")
BANDS_OWN = {
    "GratefulDead": ("tiedye", "art", "rose", "drive", "liquid", "sea", "dish", "kaleido", "works", "bounce"),
    "DeadAndCompany": ("rose", "tiedye", "drive", "sea", "liquid", "rays", "kaleido"),
    "JoeRussosAlmostDead": ("tiedye", "works", "liquid", "rose", "scope", "tunnel", "kaleido"),
    "DarkStarOrchestra": ("dish", "tiedye", "rose", "kaleido", "rays", "drive", "sea"),
    "KingGizzardAndTheLizardWizard": ("tunnel", "scales", "art", "liquid", "scope", "works", "sea", "kaleido", "feathers", "bounce"),
    "BillyStrings": ("art", "drive", "rays", "scope", "rose", "works", "sea", "bounce"),
    "WidespreadPanic": ("art", "liquid", "rays", "tunnel", "tiedye", "drive", "feathers", "bounce"),
    "Phish": ("donuts", "liquid", "art", "sea", "tunnel", "kaleido", "feathers", "bounce"),
    "PigeonsPlayingPingPong": ("donuts", "feathers", "rays", "kaleido", "liquid", "scope", "bounce"),
    "Lettuce": ("donuts", "scope", "works", "liquid", "rays", "kaleido", "bounce"),
}
# words in a song's name that ask for a scene. The first row that fits wins
CUES = (
    (("rose", "roses", "rosalie", "scarlet", "magnolia", "bloom", "flower", "garden"), "rose"),
    (("truckin", "road", "highway", "train", "drive", "driving", "ramble", "bus", "travelin", "roadrunner"), "drive"),
    (("ocean", "sea", "ship", "sailor", "sail", "wave", "waves", "tide", "boat", "whale", "island", "harbor", "shore", "beach"), "sea"),
    (("river", "water", "lake", "flood", "rain", "wine", "oil", "honey", "slime", "lava", "fire", "burn", "burning"), "liquid"),
    (("sun", "sunshine", "sunrise", "daylight", "morning", "dawn", "light"), "rays"),
    (("time", "clock", "machine", "gears", "wheel", "wheels", "engine"), "works"),
    (("bird", "birds", "peacock", "eagle", "crow", "blackbird", "feather", "feathers", "wing", "wings", "eyes"), "feathers"),
    (("mirror", "prism", "jewel", "crystal", "diamond"), "kaleido"),
    (("dark star", "space", "star", "stars", "moon", "tunnel", "nonagon", "infinity", "gravity"), "tunnel"),
    (("lightning", "thunder", "storm", "electric", "wire", "string", "strings", "shock"), "scope"),
    (("dragon", "snake", "lizard", "gator", "reptile", "fish", "serpent"), "scales"),
    (("color", "colors", "rainbow", "shirt"), "tiedye"),
)


# A song that has been going for nine minutes goes deep: scenes to get lost in
DEEP = ("tunnel", "liquid", "dish", "feathers")
BANDS_DEEP = {
    "GratefulDead": ("tunnel", "liquid", "dish"),
    "KingGizzardAndTheLizardWizard": ("tunnel", "liquid", "feathers"),
    "Phish": ("dish", "tunnel", "liquid"),
    "BillyStrings": ("scope", "tunnel"),
    "WidespreadPanic": ("liquid", "tunnel", "feathers"),
}
EVERY, DEEP_AT = 180.0, 540.0  # seconds: how long a scene stays in a long song, and from when the song counts as deep
# The scenes the app had before, and what each has become. An owner's lists in ui.json may still use the old names.
OLD = dict(
    swirl="tiedye",
    sunburst="rays",
    plasma="dish",
    oil="dish",
    nonagon="tunnel",
    ripple="sea",
    trails="rose",
    milk="liquid",
    stars="tunnel",
    fire="liquid",
    drip="liquid",
    storm="scope",
    aurora="dish",
    dvd="bounce",
    lino="feathers",
    rings="donuts",
    fuzz="scope",
    roses="art",
    flash="art",
    strings="scope",
    infinity="kaleido",
    fuse="rays",
)


def known(names):
    """A list of scene names, old ones and new ones, as new ones: each once, and nothing that isn't a scene."""
    return list(dict.fromkeys(n for n in (OLD.get(q, q) for q in names) if n in SCENES))


def make(kind, st, stops=None):
    """The scene, ready to draw. stops: this show and the ones after it, for the drive."""
    if kind == "drive":
        return road.Drive(st, stops or [(st.v.date, st.v.venue)])
    return SCENES[kind](st)


def order(code, seed, own=None, art=True):
    """The show's scenes, in the order it shows them. One of the first two of the band's list comes first; the rest are dealt by the show.
    own: the owner's list for this band, `scenes` in ui.json. art: False leaves the band's pictures out (`art` in ui.json)."""
    names = known(own or ()) or list(BANDS_OWN.get(code, GENERAL))
    if not art:
        names = [n for n in names if n != "art"] or ["rose"]
    r = Rand(seed % 999983 + 71)
    r.next()
    first = names.pop(r.i(0, min(2, len(names))) if own or code in BANDS_OWN else r.i(0, len(names)))
    for i in range(len(names) - 1, 0, -1):
        j = r.i(0, i + 1)
        names[i], names[j] = names[j], names[i]
    return [first] + names


def cue(title, own=()):
    """The scene that a song's name asks for, or None. Whole words only. own: the owner's rows, `cues` in ui.json; they are asked first."""
    t = " " + re.sub(r"[^a-z0-9]+", " ", str(title or "").lower()) + " "
    for words, scene in (*own, *CUES):
        if any(f" {re.sub(r'[^a-z0-9]+', ' ', w.lower()).strip()} " in t for w in words if w.strip()) and known([scene]):
            return known([scene])[0]
    return None


def scene_for(names, n, N, title, elapsed, code, shown=None, own_cues=()):
    """The scene for this moment of a show, or None to stay with the one that is on.

    names: order() of the show. n, N: which song it is, and of how many. elapsed: seconds into the song. shown: the scene on the screen.
    A song always gets the same scene, whenever the art is opened. In a long song the next one comes every three minutes."""
    step = int(max(0.0, elapsed) // EVERY)
    asked = cue(title, own_cues) if step == 0 else None
    if step == 0 and N > 1 and n >= N:
        want = names[0]  # the last song comes home
    elif asked:
        want = asked
    elif elapsed >= DEEP_AT:
        deep = BANDS_DEEP.get(code, DEEP)
        want = deep[step % len(deep)]
    else:
        want = names[(max(1, n) - 1 + step) % len(names)]
    if want == shown:  # never the same scene twice in a row
        i = names.index(want) if want in names else -1
        return next((q for q in names[i + 1 :] + names[: max(0, i)] if q != shown), None)
    return want
