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


class Chooser:
    """The `anim.Art` for a moment of a show. A show's order is dealt at its first choice and kept, so that a venue
    that comes later, which can change the show's seed, does not deal it again.

    settings: what `ui.json` gave. artists: a call that gives the dates of each band. venue_of: the venue of a date.
    The last two are what the stops of the drive are read from.
    """

    def __init__(self, settings, artists, venue_of):
        self._settings, self._artists, self._venue_of = settings, artists, venue_of
        self._shows = {}  # (collection, date) -> (order, spare, the owner's cues)

    def __call__(self, view, titles, elapsed, step):
        """view: the `ShowView` of what plays. titles: the raw title of every song. elapsed: seconds into the song,
        0 when not known. step: passed on as it is."""
        key = (view.collection, tuple(view.date))
        if key not in self._shows:
            self._shows[key] = self._deal(view)
        order, spare, cues = self._shows[key]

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

    def _deal(self, view):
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
        return tuple(program.order(code, seed, own, art=art)), spare, cues
