"""Which scenes the full-screen art of the paper look may show, as `papermoon.program` decides it.

`Chooser` is called on `ui-app`: it draws nothing and reads no file.
"""
import re

from timemachine.ui import anim, paper
from timemachine.ui.papermoon import program
from timemachine.ui.papermoon.night import Night
from timemachine.ui.text import clean_track

# `program.cue` reads only these. A word without any of them would be matched wrongly, so it is not passed on
READABLE = re.compile("[a-z0-9]")
TOUR = 7  # the dates after a show that the drive looks at for its stops


def _next_dates(artists, code, date):
    """The first TOUR dates of `artists` after `date`, which is (month, day, year), on which `code` plays."""
    month, day, year = date
    this = f"{year:04}-{month:02}-{day:02}"
    return tuple(sorted(iso for iso, bands in artists.items() if iso > this and code in bands)[:TOUR])


class Chooser:
    """The `anim.Art` for a moment of a show. A show's order is dealt at its first choice and kept, so that a venue
    that comes later, which can change the show's seed, does not deal it again.

    settings: what `ui.json` gave. artists: a call that gives the dates of each band. venue_of: the venue of a date.
    The last two are what the stops of the drive are read from.

    `tour` holds the dates whose venues the drive of the show last chosen for would like to know, and () when that
    show has no drive. It is replaced whole, so another thread may read it.
    """

    def __init__(self, settings, artists, venue_of):
        self._settings, self._artists, self._venue_of = settings, artists, venue_of
        self._shows = {}  # (collection, date) -> (order, spare, the owner's cues, the tour)
        self.tour = ()

    def __call__(self, view, titles, elapsed, step):
        """view: the `ShowView` of what plays. titles: the raw title of every song. elapsed: seconds into the song,
        0 when not known. step: passed on as it is."""
        key = (view.collection, tuple(view.date))
        if key not in self._shows:
            self._shows[key] = self._deal(view, titles)
        order, spare, cues, self.tour = self._shows[key]

        def names(n, seconds):
            """The scene of song n at this second, then the rest of the order from there on, round."""
            raw = titles[n - 1] if 0 < n <= len(titles) else ""
            title = clean_track(raw, n) if raw else ""
            want = program.scene_for(order, n, view.N, title, seconds, view.collection, None, cues)
            if want not in order:  # a cue or a deep scene
                return (want, *order)
            i = order.index(want)
            return order[i:] + order[:i]

        return anim.Art(
            step=step,
            part=(view.n, int(max(0.0, elapsed) // program.EVERY)),
            names=names(view.n, elapsed),
            spare=spare,
            then=names(view.n + 1, 0.0) if view.n < view.N else (),
        )

    def stops(self, view):
        """This show, then those of the band's next dates whose venue is known, each as ((month, day, year), venue).
        view: a `papermoon` view of the show. Only plain reads, on the thread that makes the drive."""
        artists = self._artists()
        stops = [(tuple(view.date), view.venue)]
        for iso in _next_dates(artists, view.code, view.date):
            # a venue is known by date: it is the one of the date's first band
            venue = self._venue_of(iso) if artists[iso][0] == view.code else ""
            if venue:
                year, month, day = map(int, iso.split("-"))
                stops.append(((month, day, year), venue))
        return stops

    def _deal(self, view, titles):
        code, art = view.collection, self._settings.art
        entry = self._settings.bands.get(code, {})
        own = entry.get("scenes")
        seed = Night(paper.view_of(view)).seed
        cues = tuple(
            (tuple(w for w in words if READABLE.search(w.lower())), scene)
            for words, scene in entry.get("cues", ())
            if art or program.known([scene]) != ["art"]
        )
        spare = tuple(program.order(code, seed, art=art)) if own else ()
        order = tuple(program.order(code, seed, own, art=art))
        drives = "drive" in order or any(
            program.cue(clean_track(raw, n), cues) == "drive" for n, raw in enumerate(titles, 1) if raw)
        tour = _next_dates(self._artists(), code, view.date) if drives else ()
        return order, spare, cues, tour
