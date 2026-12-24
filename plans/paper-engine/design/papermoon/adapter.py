"""From the app's own words to this design. Nothing here imports the app: a show is anything with the fields of screens.ShowView, a row
anything with the fields of screens.RowView. This is the only place that knows both sides."""

import re

from .night import Night, View
from .words import tidy

KINDS = {"SOUNDBOARD": "sbd", "MATRIX": "matrix", "AUDIENCE": "aud", "FM": "fm", "WEBCAST": "webcast"}  # showdata.classify -> View.kind


def view(s, name, clean=lambda title, n: title, kind=None):
    """A ShowView as a View. name: the band's screen name (theme.band(...)[0]). clean: text.clean_track, which knows the archive's file names.
    kind: the kind of tape, when the app passes it on; ShowView itself only tells soundboards and matrixes apart from the rest."""
    get = lambda field, other=None: getattr(s, field, other)
    frac = get("frac")
    try:
        frac = min(1.0, max(0.0, float(frac)))
    except (TypeError, ValueError):
        frac = 0.0
    n, N = max(1, int(get("n") or 1)), max(1, int(get("N") or 1))
    track = tidy(clean(get("track") or "", n))
    return View(
        band=name,
        code=s.collection,
        date=tuple(s.date),
        venue=get("venue") or "",
        track=track,
        n=n,
        N=N,
        frac=0.0 if frac != frac else frac,
        kind=KINDS.get(str(kind).upper(), "") if kind else "sbd" if get("sbd") else "matrix" if get("mtx") else "",
        room=get("room") or "",
        tapes=int(get("tapes") or 1),
        bands=int(get("bands") or 1),
        offline=bool(get("offline")),
        flac=bool(get("flac")),
        kept=bool(get("fav")),
    )


def same_stage(a, b):
    """Can two views share one Night? Only the song, its place in the show and its progress may differ. Then `night.v = new_view` is all it
    takes, and nothing has to be laid out again. A progress update must never make a new Night."""
    return (a.code, a.band, a.date, a.venue, a.kind, a.room, a.flac, a.saved, a.part) == (
        b.code,
        b.band,
        b.date,
        b.venue,
        b.kind,
        b.room,
        b.flac,
        b.saved,
        b.part,
    )


def stage(v, now=None):
    """The Night for a view: the one that is on, if it can stay, else a new one."""
    if now is not None and same_stage(now.v, v):
        now.v = v
        return now
    return Night(v)


def face(name, code, years=None):
    """The show that stands for a band where there is no date: in the artist list, and while shows are collected. Midsummer in the middle of
    its years. years: (first, last), as from theme.year_range; last may be None."""
    first, last = years or (2000, 2000)
    return View(name, code, (6, 21, (first + (last or 2026)) // 2))


SMALL = re.compile(r"\b(Fm|Ip|Mac|Wi-fi|Id)\b")


def sentence(t):
    """RANDOM SHOW -> Random show. A name that is not all capitals is left as it is."""
    if t != t.upper():
        return t
    return SMALL.sub(lambda m: {"Fm": "FM", "Ip": "IP", "Mac": "MAC", "Wi-fi": "Wi-Fi", "Id": "ID"}[m.group()], t[:1] + t[1:].lower())


def items(rows, current=None, dots=0):
    """RowViews as the rows that lists.rows() draws: (name, value, flags). current: the text of the row in use. dots: how many follow a row
    that is still searching, 0 to 3."""
    out = []
    for r in rows:
        kind = getattr(r, "kind", "item")
        name, value = sentence(r.text), getattr(r, "value", "") or ""
        if kind == "searching":
            name += "." * dots
        if getattr(r, "stars", None) is not None:
            n = getattr(r, "reviews", 0)
            rest = " ".join(q for q in (f"{n:,} review{'' if n == 1 else 's'}" if n else "", value) if q)
            value = (r.stars, rest) if n else (rest or "Not rated")
        out.append((name, value, "dim" if kind in ("muted", "searching") else "on" if current is not None and r.text == current else ""))
    return out


class Posted:
    """The shows as motion.Dialer wants to know them, from the app's Dial posts, which carry one date at a time.

    seen = Posted(view, show_days, year_counts); dialer = Dialer(seen, view.date)       for the first post
    seen.take(view, show_days, year_counts); dialer.turn(view.date, hot)                for every one after it
    """

    def __init__(self, v, days, counts):
        self.take(v, days, counts)

    def take(self, v, days, counts):
        self.v, self.lit, self.counts = v, frozenset(days or ()), dict(counts or {})
        self.by = {tuple(v.date)} if v.date[1] in self.lit else set()

    def days(self, month, year):
        return self.lit

    def view(self, date):
        return self.v
