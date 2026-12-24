"""Looks for crashes and for anything that is not the same twice.

    python3 tools/papermoon/soak.py scenes 60            every full-screen scene, on shows of all bands, at moments picked at random
    python3 tools/papermoon/soak.py scenes 60 liquid,sea only these
    python3 plans/paper-engine/design/tools/soak.py hands 60   random knobs and buttons on the whole design, on made-up time

A third number picks another run: python3 tools/papermoon/soak.py scenes 60 liquid 7
"""

import collections
import json
import os
import random
import sys
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(os.path.dirname(HERE)), HERE]
import numpy as np  # noqa: E402

from timemachine.ui.papermoon import program  # noqa: E402
from timemachine.ui.papermoon.night import Night, View  # noqa: E402
from timemachine.ui.papermoon.record import MR, MX, MY, through  # noqa: E402

DATA = os.path.join(HERE, "data")


def scenes(seconds, only=(), run=0):
    np.seterr(all="raise", under="ignore")
    bands, venues = (json.load(open(os.path.join(DATA, f))) for f in ("bands.json", "venues.json"))
    by = collections.defaultdict(list)
    for c, d, v in json.load(open(os.path.join(DATA, "shows.json"))):
        by[c].append((tuple(d), v))
    bad, count, r = {}, collections.Counter(), random.Random(run + 11)
    note = lambda key, what: bad.setdefault(key, [0, what]).__setitem__(0, bad[key][0] + 1)

    def make(kind, code, name, date, venue, kept, n):
        st = Night(View(name, code, date, venue, "x", n, 14, 0.4, "sbd", kept=kept))
        stops = [x for x in by.get(code, []) if x[0][2] == date[2] and x[0][:2] >= date[:2]][:8]
        return st, program.make(kind, st, stops or None)

    end = time.time() + seconds
    while time.time() < end:
        for kind in only or program.SCENES:
            code, name, (y0, y1) = r.choice(bands)
            made_up = (r.randint(1, 12), r.randint(1, 28), r.randint(y0, y1)), r.choice(venues)
            date, venue = r.choice(by[code]) if by.get(code) else made_up
            what = (kind, code, name, date, venue, r.random() < 0.3, r.randint(1, 22))
            try:
                st, scene = make(*what)
            except Exception as e:
                note((kind, "making it", repr(e)[:80]), what)
                continue
            t0 = r.uniform(0, 3600) if r.random() < 0.5 else r.uniform(0, 60)
            for i in range(60):
                t0 = r.uniform(0, 3600) if i % 12 == 0 and i else t0
                try:
                    img = scene.draw(t0 + i % 12 / 30)
                    count[kind] += 1
                    assert img.shape == (128, 160, 3) and np.isfinite(img).all(), "shape, or not finite"
                    assert img.min() > -40 and img.max() < 340, f"range {img.min():.0f} to {img.max():.0f}"
                except Exception as e:
                    note((kind, "drawing", repr(e)[:80]), (what, t0 + i % 12 / 30))
            if r.random() < 0.25:  # a scene made again draws the same picture for the same moment
                if kind == "liquid":  # paint has a past: the same twenty pictures in a row
                    a, b = ([s.draw(1 + i / 30) for i in range(20)][-1] for s in (make(*what)[1], make(*what)[1]))
                else:
                    a, b = scene.draw(t0 + 0.37), make(*what)[1].draw(t0 + 0.37)
                if np.abs(a - b).max() > 0.01:
                    note((kind, "not the same twice", ""), what)
                for p in (0.01, 0.2, 0.5, 0.8, 0.97):
                    through(st, a, b, p)
                    through(st, a, b, p, MX, MY, MR)
    print(f"{sum(count.values()):,} pictures of {len(count)} scenes, {len(bad)} kinds of problem")
    for k, v in bad.items():
        print("  ", *k, v)
    return not bad


def hands(seconds, run=0, repo="~/gizzstream"):
    try:
        import hands as X
    except ModuleNotFoundError:  # it drives the whole design and is not part of the app
        sys.exit("soak.py hands needs hands.py, which stays in the design folder: "
                 "python3 plans/paper-engine/design/tools/soak.py hands 60")

    r, end, bad, seen, log = random.Random(run * 7 + 1), time.time() + seconds, {}, collections.Counter(), []
    h, t, later, keys = X.Hands(repo, art_after=3.0), 0.0, [], list(X.KEYS)
    while time.time() < end:
        calm = type(h.screen).__name__ in ("Playing", "Art", "Travel")  # leave these alone long enough to get somewhere
        if r.random() < (0.008 if calm and run % 2 == 0 else 0.05):
            k = r.choice(keys)
            log.append((round(t, 2), k, type(h.screen).__name__))
            later += [(t + i * 0.07, e) for i, e in enumerate(X.from_key(k, h))]
            if r.random() < 0.3:  # a fast spin
                later += [
                    (t + r.random() * 0.3, X.from_key(r.choice(("\x1b[C", "\x1b[A", "\x1b[B", "\x1b[D", "m", "M")), h)[0])
                    for _ in range(r.randint(1, 7))
                ]
                later.sort(key=lambda x: x[0])
        if r.random() < 0.001:
            t += r.uniform(5, 45)  # a long silence
        try:
            while later and later[0][0] <= t:
                h.event(later.pop(0)[1], t)
            img = h.draw(t)
            seen[type(h.screen).__name__] += 1
            assert img.shape == (128, 160, 3)
            if h.ahead and r.random() < 0.3 and not h.ahead.done():
                h.ahead.result()
        except Exception as e:
            bad.setdefault(repr(e)[:100], (traceback.format_exc()[-900:], log[-6:]))
            h.go(X.Dial(h))
            h.held, later = None, []
        t += 1 / 30
    print(f"{sum(seen.values()):,} pictures, {t / 60:.0f} minutes of use, {len(bad)} kinds of crash", dict(seen))
    for k, (trace, keys_) in bad.items():
        print("---", k, keys_)
        print(trace)
    return not bad


if __name__ == "__main__":
    what, secs, *more = (sys.argv[1:] + ["scenes", "30"])[: max(2, len(sys.argv) - 1)] if len(sys.argv) > 2 else ("scenes", "30")
    ok = (
        hands(float(secs), int(more[0]) if more else 0)
        if what == "hands"
        else scenes(float(secs), more[0].split(",") if more and more[0] else (), int(more[1]) if len(more) > 1 else 0)
    )
    sys.exit(0 if ok else 1)
