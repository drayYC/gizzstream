"""What the words of a show need to fit: song names, the sign, the Dial's two lines. Nothing is drawn here and nothing is ever cut in the middle
of a word while there is another way."""

import functools
import re

from . import places
from .letters import BOLD, fit_to, flow_lines, plain, SONG, TEXT


# ------------------------------------------------------------------ words
def tidy(t):
    """A song's name as it should be read: one kind of arrow, no notes about the tape."""
    t = re.sub(r"\s*(?:-+>|\u2192|>{1,2})\s*", " > ", plain(str(t or "")))
    t = re.sub(r"\s*[\[(](?:live|enc(?:ore)?|sbd|aud|remaster(?:ed)?|\d{1,2}:\d\d)[\])]", "", t, flags=re.I)
    t = re.sub(r"\s+_\s+", " / ", t).replace("_", " ")
    return re.sub(r"\s+", " ", t).strip(" ,;/-_").replace(" >  ", " > ")


MARK = re.compile(r"\s+([>/&])\s+")
WEAK = {
    "a": 26,
    "an": 26,
    "the": 26,
    "my": 20,
    "your": 20,
    "la": 26,
    "de": 20,
    **dict.fromkeys(("of", "to", "in", "on", "at", "for", "and", "&", "by", "with", "from", "or"), 12),
}


def _lines(t, face, cap, w, n):
    """The best way to set t in exactly n lines at this size: (cost, lines), or None. The best place to turn is after a mark or
    before a bracket, then after a comma; the worst is after "the". A line never starts with a mark."""
    words = t.split()
    k = len(words)
    toll = {}
    for c in range(1, k):
        if words[c] in (">", "/", "&"):
            continue
        last = words[c - 1]
        toll[c] = (0 if last in (">", "/") or words[c][0] in "([" else 12 if last[-1] in ",;:" else 26) + WEAK.get(
            last.strip("([,").casefold(), 0
        )
    size = lambda i, j: face.width(" ".join(words[i:j]), cap)
    best = None
    for cut in [()] if n == 1 else [(i,) for i in toll] if n == 2 else [(i, j) for i in toll for j in toll if j > i]:
        ends = (0,) + cut + (k,)
        sizes = [size(a, b) for a, b in zip(ends, ends[1:])]
        if max(sizes) <= w:
            cost = (max(sizes) - min(sizes)) * 0.45 + sum(toll[c] for c in cut)
            if best is None or cost < best[0]:
                best = cost, tuple(" ".join(words[a:b]) for a, b in zip(ends, ends[1:]))
    return best


@functools.lru_cache(maxsize=512)
def fit_song(t, w=150.0):
    """Pages of (cap, lines). One page for nearly every song; a long chain of songs turns over instead of being cut."""
    t = tidy(t)
    if not t:
        return ()
    for cap in (21, 20, 19, 18, 17, 16, 15, 14.5, 14, 13.5):  # one line for as long as it is no smaller than two would be
        if SONG.width(t, cap) <= w:
            return ((cap, (t,)),)
    for n, caps in ((2, (13.4, 13, 12.6, 12.2, 11.8, 11.4, 11, 10.5, 10)), (3, (8.9, 8.6, 8.3))):
        first, best = None, None
        for cap in caps:
            got = _lines(t, SONG, cap, w, n)
            if got:
                first = first or cap
                if first - cap > 2:
                    break
                cost = got[0] + (first - cap) * 15  # a better turn is worth a slightly smaller letter
                if best is None or cost < best[0]:
                    best = cost, cap, got[1]
        if best:
            return ((best[1], best[2]),)
    if " " not in t:  # one enormous word
        for cap in (15, 14, 13, 12, 11, 10, 9, 8.5):
            if SONG.width(t, cap) <= w:
                return ((cap, (t,)),)
        return (
            ((9, (t[: len(t) // 2] + "-", t[len(t) // 2 :])),)
            if SONG.width(t[len(t) // 2 :], 9) <= w - 6
            else fit_song(t[: len(t) // 2] + "-", w) + fit_song(t[len(t) // 2 :], w)
        )
    cut = [m.end() for m in MARK.finditer(t)] or [t.find(" ", len(t) // 2) + 1 or t.rfind(" ") + 1]
    mid = min(cut, key=lambda c: abs(c - len(t) / 2))  # turn over at the song nearest the middle
    return fit_song(t[:mid].strip(), w) + fit_song(t[mid:].strip(), w)


PAIRS = re.compile(
    r"\b(WAR|MUSIC|CIVIC|PERFORMING|OPERA|FIELD|ARTS|CONCERT|CONVENTION|HIGH|STATE|NEW|SAN|LOS|LAS|ST\.|SANTA|FORT|RED|DR\.|SPORTS|STUDENT|CASINO|EVENTS?|COMMUNITY COLLEGE|BLUE|PALM|CONEY|ROCK|LONG)$"
)


@functools.lru_cache(maxsize=512)
def fit_sign(t):
    """The turns a text needs on the sign: ((text, cap), ...). A long one is split where it reads best."""
    t = t.upper().strip()
    for cap in (7, 6.4):
        if BOLD.width(t, cap, 0.5) <= 142:
            return ((t, cap),)
    gaps = [m.start() for m in re.finditer(" ", t)]
    if not gaps:  # one enormous word
        return fit_sign(t[: len(t) // 2] + "-") + fit_sign(t[len(t) // 2 :])

    def cost(c):  # near the middle, after a comma or a dash, never just after a small word or inside "WAR MEMORIAL"
        return (
            abs(c - len(t) / 2)
            - (8 if t[c - 1] in ",-" else 0)
            + WEAK.get(t[:c].split()[-1].casefold(), 0) * 0.4
            + (9 if PAIRS.search(t[:c]) else 0)
        )

    k = min(gaps, key=cost)
    return fit_sign(t[:k].strip(" ,-")) + fit_sign(t[k:].strip(" ,-"))


def fit_place(p, w=150.0, w2=150.0):
    """The Dial's two lines: ((text, cap), (text, cap), whether the tape count still has room beside the second), once for each turn it needs:
    one for nearly every show. The town is never cut and stands still while a very long hall turns over above it."""
    town = places.place_name(p)
    size = lambda t, room, caps=(8.5, 8, 7.6, 7.2, 7): next((c for c in caps if TEXT.width(t, c) <= room), None)
    if not p["hall"]:
        why = "" if town else next((t for t in ("The tape doesn't say where", "Venue not known") if TEXT.width(t, 8.5) <= w2), "")
        return (((town or "Somewhere on the road", size(town, w) or 6.6), (why, 8.5), True),)
    more = ", ".join(p["more"])
    for room, count in ((w2, True), (w, False)):  # the tape count gives way before a name does
        for a, b in ((", ".join(q for q in (p["hall"], more) if q), town), (p["hall"], ", ".join(q for q in (more, town) if q))):
            c1, c2 = size(a, w), size(b, room)
            if c1 and c2:
                return (((a, c1), (b, c2), count),)
        for c in (7.6, 7.3, 7):  # a very long hall runs on into the second line
            lines, whole = flow_lines(", ".join(q for q in (p["hall"], more, town) if q), TEXT, c, w, 2)
            lines = lines + [""] if len(lines) < 2 else lines
            if whole and TEXT.width(lines[1], c) <= room:
                return (((lines[0], c), (lines[1], c), count),)
    for c in (7.6, 7.3, 7):  # longer still: the campus or the estate it stands on is left to the sign on Playing
        lines, whole = flow_lines(", ".join(q for q in (p["hall"], town) if q), TEXT, c, w, 2)
        if whole:
            return (((lines[0], c), (lines[1] if len(lines) > 1 else "", c), False),)
    for n in (2, 3, 4):  # and the longest turn over, as the sign does
        for c in (8.5, 8, 7.6):
            lines, whole = flow_lines(p["hall"], TEXT, c, w, n)
            if whole:
                c2 = size(town, w2) or size(town, w) or 6.6
                return tuple(((ln, c), (town, c2), TEXT.width(town, c2) <= w2) for ln in lines)
    return (((fit_to(p["hall"], TEXT, 7, w), 7), (fit_to(town, TEXT, 7, w), size(town, w) or 7), False),)
