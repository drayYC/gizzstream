"""Does a show survive the design? Two checks: one of its words, quick enough to run on every show a box knows, and one of the finished
pictures, which measures every line of text where it stands: contrast, the edge of the screen, words cut short, words that touch.

    python3 tools/papermoon/check.py states          every state of the box
    python3 tools/papermoon/check.py bands           all 26 bands and one nobody knows, over their whole life: 2,379 shows
    python3 tools/papermoon/check.py shows [file]    every show of a list: rows of [band, [month, day, year], venue]
    python3 tools/papermoon/check.py bands 0 2       only one half of them (part 0 of 2), to run two at once
"""

import collections
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [p for p in (os.path.dirname(os.path.dirname(HERE)), HERE) if p not in sys.path]
import numpy as np  # noqa: E402
from PIL import Image, ImageFilter  # noqa: E402

from timemachine.ui.papermoon import letters, messages, places  # noqa: E402
from timemachine.ui.papermoon.core import H, W, window  # noqa: E402
from timemachine.ui.papermoon.dial import dial  # noqa: E402
from timemachine.ui.papermoon.letters import BOLD, line_box, MON, SONG, TEXT  # noqa: E402
from timemachine.ui.papermoon.night import Night, View  # noqa: E402
from timemachine.ui.papermoon.playing import playing  # noqa: E402
from timemachine.ui.papermoon.record import MR, MX  # noqa: E402
from timemachine.ui.papermoon.standing import pressed  # noqa: E402
from timemachine.ui.papermoon.words import fit_place, fit_sign, fit_song, tidy  # noqa: E402


def only_letters(t):
    return "".join(c for c in str(t).casefold() if c.isalnum())


def check_words(venue, tracks=()):
    """What would go wrong with these words, as a list of (what, text). Empty when all of it can be read."""
    bad = []
    p = places.read(venue)
    town = places.place_name(p)
    kept = only_letters(p["hall"] + "".join(p["more"]) + p["town"] + p["state"])
    turns = [t for s in [p["hall"], *p["more"], town] if s for t in fit_sign(s)]
    if only_letters("".join(t for t, _ in turns)) != kept:
        bad.append(("sign lost letters", venue))
    if any(BOLD.width(t, c, 0.5) > 143 for t, c in turns):
        bad.append(("sign too wide", venue))
    for w2 in (150.0, 108.0):
        pages = fit_place(p, 150.0, w2)
        if any("\u2026" in a[0] + b[0] for a, b, _ in pages):
            bad.append(("venue cut on the Dial", venue))
            break
        if any(max(TEXT.width(*a), TEXT.width(*b)) > 151 for a, b, _ in pages):
            bad.append(("venue too wide on the Dial", venue))
            break
        if len(pages) > 1:
            bad.append(("hall takes turns on the Dial", venue))
            break
    for t in tracks:
        pages = fit_song(t)
        if only_letters("".join("".join(ls) for _, ls in pages)) != only_letters(tidy(t)):
            bad.append(("song lost letters", t))
        if any(SONG.width(ln, cap) > 151 for cap, ls in pages for ln in ls):
            bad.append(("song too wide", t))
        if len(pages) > 1:
            bad.append(("song takes two turns", t))
    return bad


def _lum(rgb):
    c = np.asarray(rgb, np.float32) / 255
    c = np.where(c <= 0.03928, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return c[..., 0] * 0.2126 + c[..., 1] * 0.7152 + c[..., 2] * 0.0722


def look_at(draw):
    """Draw once and measure every line of text in the finished picture: [(text, cap, box, contrast with what touches it)]."""
    letters.PROBE = []
    pressed.cache_clear()
    try:
        img = np.clip(draw(), 0, 255)
        lines = {(t, cap, round(x, 1), round(y, 1)): (t, f, cap, x, y, an, tr) for t, f, cap, x, y, an, tr in letters.PROBE if t.strip()}
    finally:
        letters.PROBE = None
    lum = _lum(img)
    out = []
    for t, f, cap, x, y, an, tr in lines.values():
        m, x0, y0 = line_box(t, f, cap, x, y, an, tr)
        ys, xs = np.nonzero(m > 0.25)
        if not len(ys):
            continue
        box_ = (x0 + xs.min(), y0 + ys.min(), x0 + xs.max() + 1, y0 + ys.max() + 1)
        s, m = window(m, x0, y0, 2)
        if s is None:
            continue
        big = np.asarray(Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3)), np.float32) / 255
        ring = (big > 0.5) & (m < 0.12)
        core_ = m >= max(0.55, float(m.max()) * 0.9)
        if not ring.any() or not core_.any():
            continue
        a = float(np.median(lum[s][core_]))
        near = lum[s][ring]
        b = float(np.percentile(near, 95 if a > np.median(near) else 5))
        out.append((t, cap, box_, (max(a, b) + 0.05) / (min(a, b) + 0.05), (s, m)))
    return img, out


def _meet(a, b):
    """Do two lines of text share ink?"""
    f = np.zeros((H, W), np.float32)
    f[a[0]] = a[1]
    return int((np.minimum(f[b[0]], b[1]) > 0.3).sum()) > 1


def check_picture(view, days=(), counts=None):
    """Draw Playing and the Dial for one show and look at the result. (problems, lowest contrast, the two pictures)"""
    st = Night(view)
    bad, low = [], 99.0
    pics = []
    for name, draw in (
        ("Playing", lambda: playing(st, 3.0)),
        ("Dial", lambda: dial(st, days or {view.date[1]}, counts or {view.date[2]: 1}, hot=view.date[1] % 3)),
    ):
        img, lines = look_at(draw)
        pics.append(img)
        for t, cap, (x0, y0, x1, y1), c, _ in lines:
            low = min(low, c)
            if c < 4.5:
                bad.append((f"{name}: contrast {c:.1f}", t))
            if x0 < 0 or y0 < 0 or x1 > W or y1 > H:
                bad.append((f"{name}: runs off the edge", t))
            if "\u2026" in t:
                bad.append((f"{name}: cut", t))
        for i, (t, _, a, _, ma) in enumerate(lines):
            for u, _, b, _, mb in lines[i + 1 :]:
                if min(a[2], b[2]) - max(a[0], b[0]) > 0 and min(a[3], b[3]) - max(a[1], b[1]) > 0 and _meet(ma, mb):
                    bad.append((f"{name}: touching", f"{t} / {u}"))
        for t, _, b, _, _ in lines:
            if t in MON or t == str(view.date[1]) or t == str(view.date[2]):
                if b[2] > MX - MR - 1:
                    bad.append((f"{name}: date reaches the moon", t))
    return bad, low, pics


# ------------------------------------------------------------------ the checks themselves
DATA = os.path.join(HERE, "data")
KINDS = ("sbd", "aud", "matrix", "fm", "webcast", "")


class Tally:
    def __init__(self):
        self.n, self.bad, self.first, self.low, self.t0 = 0, collections.Counter(), {}, (99.0, ""), time.time()

    def add(self, who, problems, low):
        self.n += 1
        self.low = min(self.low, (round(low, 2), str(who)))
        for what, text in problems:
            key = what.split(" contrast")[0] + (" contrast" if "contrast" in what else "")
            self.bad[key] += 1
            self.first.setdefault(key, []).append((who, what, text))

    def tell(self, name):
        print(
            f"{name}: {self.n:,} drawn in {time.time() - self.t0:.0f} s, {sum(self.bad.values())} problems, lowest contrast {self.low[0]} ({self.low[1]})"
        )
        for k, v in self.first.items():
            print(f"   {k}: {self.bad[k]}")
            for q in v[:8]:
                print("      ", *q)
        return not self.bad


def show(tally, view, days, counts):
    try:
        bad, low, _ = check_picture(view, days, counts)
    except Exception as e:
        bad, low = [(f"failed: {e!r}"[:90], view.venue)], 0
    tally.add((view.code, view.date), bad, low)


MOVING = ("S04b2-dial-rolling", "S09-travel-random")  # caught half way: "8" and "9" share the reel, the year runs over bright paper
HOLDING = ("S06g-hold", "S25i-hold-save", "S25j-hold-remove", "M18-hold-screen-off", "M19-hold-tape")  # the strip lies over the top line
LISTS = (
    "S08",
    "S10",
    "S11a",
    "S11b",
    "S16a",
    "S16b",
    "S16c",
    "S22",
    "S24",
    "S25d",
    "S25e",
    "S25f",
    "L01",
)  # rows fade where the list goes on


def states():
    """Every state of the box."""
    import samples

    t = Tally()
    for name, (_, draw) in {**samples.screens(), **samples.more()}.items():
        if name in MOVING:
            continue
        samples._night.clear()  # nothing may come from a drawing that was kept
        _, lines = look_at(draw)
        if name in HOLDING:
            lines = [q for q in lines if q[2][1] > 24 or q[0].startswith("HOLD")]
        if name.startswith(LISTS):
            lines = [q for q in lines if q[2][1] > 8 and q[2][3] < 116]
        bad = [(f"contrast {c:.1f}", text) for text, _, _, c, _ in lines if c < 4.5]
        bad += [("runs off the side", text) for text, _, b, _, _ in lines if b[0] < 0 or b[2] > W] + [
            ("cut", text) for text, *_ in lines if "\u2026" in text
        ]
        for i, (text, _, a, _, m) in enumerate(lines):
            bad += [
                ("touching", f"{text} / {u}")
                for u, _, b, _, m2 in lines[i + 1 :]
                if min(a[2], b[2]) > max(a[0], b[0]) and min(a[3], b[3]) > max(a[1], b[1]) and _meet(m, m2)
            ]
        t.add(name, bad, min((c for _, _, _, c, _ in lines), default=99))
    for i, (code, name, _) in enumerate(samples.BANDS):  # every band's name, where one long name would be enough to go wrong
        for what, draw in (
            ("collecting", lambda: messages.collecting(samples.home(), 98765, name, samples.band_nights(), i)),
            (
                "switching",
                lambda: messages.message(
                    samples.band_nights()[i], name, "", ((None, "Getting their shows"), (None, "Back in a few seconds")), "work", 0.35
                ),
            ),
        ):
            _, lines = look_at(draw)
            bad = [("cut", text) for text, *_ in lines if "\u2026" in text]
            for j, (text, _, a, _, m) in enumerate(lines):
                bad += [
                    ("touching", f"{text} / {u}")
                    for u, _, b, _, _ in lines[j + 1 :]
                    if min(a[2], b[2]) + 2 > max(a[0], b[0]) and min(a[3], b[3]) > max(a[1], b[1])
                ]
            t.add(f"{what} {code}", bad, min((c for _, _, _, c, _ in lines), default=99))
    return t.tell("states")


def bands(part=0, of=1):
    """Real venue lines and song names from archive.org, dealt to every band for every year of its life, on every date of the year."""
    all_ = [tuple(b) for b in json.load(open(os.path.join(DATA, "bands.json")))] + [
        ("SomeBandNobodyKnows", "Some Band Nobody Knows", [1961, 2026])
    ]
    venues, songs = (json.load(open(os.path.join(DATA, f))) for f in ("venues.json", "songs.json"))
    dates = [(m, d) for m in range(1, 13) for d in range(1, (31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)[m - 1] + 1)]
    t, i = Tally(), 0
    for code, name, (y0, y1) in all_:
        for y in range(y0, y1 + 1):
            for _ in range(3):
                i += 1
                if i % of != part:
                    continue
                N = 1 + (i * 11) % 90
                v = View(
                    name,
                    code,
                    (*dates[(i * 37) % 366], y),
                    venues[(i * 53) % len(venues)],
                    songs[(i * 17) % len(songs)],
                    1 + (i * 7) % N,
                    N,
                    (i % 10) / 10,
                    KINDS[i % 6],
                    ("", "Living Room", "Master Bedroom + Kitchen")[i % 3],
                    tapes=1 + i % 14,
                    bands=1 + (i % 5 == 0) * 2,
                    offline=i % 9 == 0,
                    kept=i % 4 == 0,
                )
                show(t, v, set(range(1, 29, 1 + i % 5)), {q: 1 + (q * 7) % 60 for q in range(y0, y1 + 1)})
    return t.tell("bands")


def shows(path=os.path.join(DATA, "shows.json"), part=0, of=1):
    rows, songs = json.load(open(path)), json.load(open(os.path.join(DATA, "songs.json")))
    names = {c: n for c, n, _ in json.load(open(os.path.join(DATA, "bands.json")))}
    years, days, t = collections.defaultdict(collections.Counter), collections.defaultdict(set), Tally()
    for c, d, _ in rows:
        years[c][d[2]] += 1
        days[c, d[0], d[2]].add(d[1])
    for i, (c, d, v) in list(enumerate(rows))[part::of]:
        N = 6 + (i * 7) % 45
        view = View(
            names.get(c, c),
            c,
            tuple(d),
            v,
            songs[(i * 31) % len(songs)],
            1 + (i * 5) % N,
            N,
            (i % 10) / 10,
            KINDS[i % 6],
            ("", "", "Living Room + Kitchen")[i % 3],
            tapes=1 + i % 12,
            kept=i % 7 == 0,
        )
        show(t, view, days[c, d[0], d[2]], dict(years[c]))
    return t.tell("shows")


if __name__ == "__main__":
    what, *more = sys.argv[1:] or ["states"]
    numbers = [int(x) for x in more if x.isdigit()]
    ok = (
        shows(*[x for x in more if not x.isdigit()][:1] or [os.path.join(DATA, "shows.json")], *numbers)
        if what == "shows"
        else bands(*numbers) if what == "bands" else states()
    )
    sys.exit(0 if ok else 1)
