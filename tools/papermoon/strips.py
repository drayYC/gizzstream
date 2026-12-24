"""Every animation as a strip: the same moments of it, one below the other. Name -> (what it shows, the moments in seconds, a function that draws them)."""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [p for p in (os.path.dirname(os.path.dirname(HERE)), HERE) if p not in sys.path]
from timemachine.ui.papermoon import favorites, gallery, motion, program  # noqa: E402
from timemachine.ui.papermoon.core import FPS  # noqa: E402
from timemachine.ui.papermoon.lists import rows  # noqa: E402
from timemachine.ui.papermoon.messages import caption, collecting, message, volume  # noqa: E402
from timemachine.ui.papermoon.motion import Dialer  # noqa: E402
from timemachine.ui.papermoon.playing import playing  # noqa: E402
from timemachine.ui.papermoon.record import MR, MX, MY, through  # noqa: E402
from timemachine.ui.papermoon.trip import Trip, hold  # noqa: E402
import samples as S  # noqa: E402

GD, KG = "GratefulDead", "KingGizzardAndTheLizardWizard"


def every(n, step, start=0.0):
    return [round(start + i * step, 4) for i in range(n)]


def dialing(date, turns, moments, shows=None):
    """The Dial at 30 pictures a second. turns: [(second, new date, knob: 0 Month, 1 Day, 2 Year)]."""
    d, out, turns = Dialer(shows or S.load(GD), date), [], list(turns)
    for f in range(int(moments[-1] * FPS + 1.5)):
        while turns and turns[0][0] <= f / FPS + 1e-6:
            _, to, hot = turns.pop(0)
            d.turn(to, hot)
        img = d.frame()
        if any(abs(f / FPS - m) < 0.5 / FPS for m in moments):
            out.append(img)
    return out


def trip(st, moments, ready, label=None, days=(), counts=None):
    """From SELECT. ready: the second the sound was there, or None."""
    t = Trip(st, 2026, days, counts, label=label)
    land = None if ready is None else ready * 20
    return [t.frame(m * 20, land if land is not None and m >= ready - 1e-6 else None) for m in moments]


def sign(st, m):
    """Playing, m seconds after the show came up: the sign turns every 2.8 s, the first time after 3.5 s."""
    turn, flip = motion.sign(m, len(st.turns))
    return playing(st, m, turn=turn, flip=flip)


def lamp(st, m, to, notice, foot=None, frac=None, n=None):
    """Paused or stopped m seconds ago: the lamp goes to `to` in 0.3 s, the sign turns in 0.2 s."""
    return playing(st, 5.0, notice=notice, foot=foot, lamp=motion.lamp(1.0, to, m), frac=frac, n=n, flip=motion.notice(m))


def rolling(st, items, a, b, moments, looks=None, full=None):
    """A list whose highlight goes from row a to row b: it covers what is left at 17 per second."""
    out, at = [], float(a)
    for f in range(int(moments[-1] * FPS + 1.5)):
        at = motion.roll(at, b, 1 / FPS) if f else at
        if any(abs(f / FPS - m) < 0.5 / FPS for m in moments):
            out.append(rows(st, items, at, looks, full=full))
    return out


def opening(st, scene, moments, back=False, at=None):
    old, new = (playing(st, 5.0) if at is None else program.make("sea", st).draw(6.0)), program.make(scene, st).draw(6.0)
    where = at or (MX, MY, MR)
    how = [motion.closing(m) if back else motion.opening(m - 1 / FPS) for m in moments]
    return [through(st, old, new, p, *where, rot=turn) for p, turn in how]


def strips():
    G, K, P = S.gd(), S.kg(), S.ph()
    stops = [(tuple(d), v) for c, d, v in S.json.load(open(S.DATA / "shows.json")) if c == GD and d[2] == 1977]
    stops = stops[next(i for i, s in enumerate(stops) if s[0] == (5, 8, 1977)) :][:8]
    weather = {
        "snow": S.night("Phish", "Phish", (12, 31, 1995), "Madison Square Garden, New York, NY", "Drowned", 7, 19, 0.3),
        "leaves": S.gd((10, 11, 1977), "Lloyd Noble Center, Norman, OK", "Bertha", 1, 20, 0.3),
        "petals": S.gd((4, 27, 1977), "Capitol Theatre, Passaic, NJ", "Bertha", 1, 20, 0.3),
        "fireflies": S.night("King Gizzard", KG, (8, 16, 2024), "Forest Hills Stadium, Queens, NY", "The Dripping Tap", 3, 14, 0.55),
    }
    out = {}

    def add(name, what, moments, f):
        out[name] = what, moments, f

    def each(name, what, moments, f):
        add(name, what, moments, lambda: [f(m) for m in moments])

    T = [0, 0.0667, 0.1333, 0.2, 0.2667, 0.3333, 0.4, 0.5, 0.6, 0.8]
    add("dial-day", "Day clicks from May 8 to May 9, 1977", T, lambda: dialing((5, 8, 1977), [(0, (5, 9, 1977), 1)], T))
    T1 = [0, 0.0333, 0.0667, 0.1, 0.1333, 0.2, 0.2667, 0.3333, 0.4333, 0.5333, 0.6667, 0.8]
    add("dial-year", "Year clicks from 1977 to 1978: the bus drives", T1, lambda: dialing((5, 7, 1977), [(0, (5, 7, 1978), 2)], T1))
    add(
        "dial-decade",
        "Year clicks from 1979 to 1980: another decade, other colors",
        T1,
        lambda: dialing((5, 8, 1979), [(0, (5, 8, 1980), 2)], T1),
    )
    add(
        "dial-spin",
        "Day clicks every 0.07 s: each click answers, the record waits for the last one",
        every(12, 0.0667),
        lambda: dialing(
            (5, 8, 1977),
            [(i * 0.07, d, 1) for i, d in enumerate([(5, 9, 1977), (5, 11, 1977), (5, 12, 1977), (5, 13, 1977), (5, 15, 1977)])],
            every(12, 0.0667),
        ),
    )
    T2 = [0, 0.0333, 0.0667, 0.1, 0.1333, 0.1667, 0.2, 0.2333, 0.2667, 0.3, 0.3333, 0.3667, 0.4, 0.4333, 0.4667]

    def tried():
        d = Dialer(S.load(GD), (5, 8, 1977))
        d.turn((5, 10, 1977), 1)
        d.frame(20)
        d.blink()
        return [d.frame() for _ in T2]

    add("dial-nothing", "SELECT on a day without a show: the lamp tries twice", T2, tried)
    off = every(11, 1 / FPS)
    add(
        "dial-lamp",
        "Day clicks to a day without a show: the lamp goes out",
        off,
        lambda: dialing((5, 9, 1977), [(0, (5, 10, 1977), 1)], off),
    )
    far = "DarkStarOrchestra", [3, 6, 2008], "Big Cypress Seminole Indian Reservation, Big Cypress Indian Reservation, FL"
    pages = [0.6, 3.2, 3.2333, 5.9667, 6.0333]
    add(
        "dial-hall",
        "A hall too long for two lines turns its page 3.2 s after the click, then every 2.8 s",
        pages,
        lambda: dialing((3, 5, 2008), [(0, (3, 6, 2008), 1)], pages, S.Shows(far[0], [*S.rows_of(far[0]), far])),
    )
    T3 = [0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.7, 0.9, 1.1, 1.4, 1.8, 2.2]
    add(
        "travel-off",
        "SELECT: the street falls away, the moon opens over you, the years run back",
        T3,
        lambda: trip(G, T3, None, days=S.MAY77, counts=S.YEARS),
    )
    T4 = [round(1.2 + x, 4) for x in (0, 0.15, 0.3, 0.45, 0.6, 0.75, 0.9, 1.05, 1.2, 1.35, 1.5, 1.7, 1.9, 2.05)]
    add("travel-land", "The show is ready 1.2 s after SELECT: the landing", T4, lambda: trip(G, T4, 1.2, days=S.MAY77, counts=S.YEARS))
    add(
        "travel-random",
        "A random show: the same flight with its name on it",
        every(8, 0.25),
        lambda: trip(K, every(8, 0.25), None, label="Random show"),
    )
    each("playing-record", "The record turns once in 16 seconds", every(8, 2.0), lambda m: playing(G, m))
    each("playing-sign", "The sign turns to its next line", [3.4, 3.5, 3.5333, 3.5667, 3.6, 3.6667, 3.7333, 3.8], lambda m: sign(G, m))
    one = S.gd(
        (5, 10, 2024),
        "Northside Tavern, Atlanta, GA",
        "Tribute: A Celebration of The Allman Brothers Band Live at Northside Tavern / Atlanta, GA on 2024-05-10",
        1,
        1,
        kind="aud",
        tapes=1,
    )
    each(
        "playing-pages",
        "A name that needs more than one page turns over every 5 s",
        [0, 4.9667, 5.0, 10.0],
        lambda m: playing(one, m, page=motion.page(m)),
    )
    for k, st in weather.items():
        each(f"playing-{k}", f"Weather: {k}", every(6, 0.5, 4.0), lambda m, st=st: playing(st, m))
    each(
        "playing-pause",
        "Paused: the lamp sinks to 38%, everything stands still",
        [0, 0.0333, 0.0667, 0.1, 0.1333, 0.1667, 0.2, 0.2333, 0.2667, 0.3],
        lambda m: lamp(K, m, 0.38, "Paused"),
    )
    each(
        "playing-stop",
        "Stopped: the lamp goes out",
        [0, 0.0333, 0.0667, 0.1, 0.1333, 0.1667, 0.2, 0.2333, 0.2667, 0.3],
        lambda m: lamp(G, m, 0.0, "Stopped", "PLAY starts over", 0.0, 1),
    )
    each(
        "playing-seek",
        "A seek: the sign says how far, for 1.2 s",
        [0, 0.0333, 0.0667, 0.1, 0.1333, 0.2, 0.6],
        lambda m: playing(K, 4.0 + m, notice="+30 sec", foot="12:41 of 18:02", frac=0.70, flip=motion.notice(m)),
    )
    each(
        "hold",
        "Holding a button: the strip fills in 0.45 s",
        [0, 0.1, 0.2, 0.3, 0.4, 0.45],
        lambda m: hold(playing(G, 4.0 + m).copy(), G, "Random show", m / 0.45),
    )
    T5 = [0, 0.0333, 0.0667, 0.1, 0.1333, 0.1667, 0.2333, 0.8, 1.25, 1.3, 1.35, 1.4, 1.5, 1.6, 1.6333, 1.7, 1.8, 1.9667]
    each(
        "favorite-playing",
        "YEAR held on Playing: the show's postmark, then its heart",
        T5,
        lambda m: favorites.saving_playing(G, m, 4.0 + m),
    )
    T6 = [0, 0.0667, 0.1, 0.1333, 0.3, 1.25, 1.35, 1.45, 1.55, 1.6333, 1.7333, 1.9]
    each("favorite-dial", "The same on the Dial", T6, lambda m: favorites.saving_dial(G, m, S.MAY77, S.YEARS, hot=1))
    T7 = [0, 0.0333, 0.0667, 0.1, 0.1333, 0.1667, 0.2, 0.2667, 0.3333]
    add("menu-roll", "One click down the menu: the small moon rolls", T7, lambda: rolling(G, S.MENU, 0, 1, T7))
    A, L = S.artists()
    i = [r[0] for r in A].index("Grateful Dead")
    add("artists-roll", "One click down the artist list: the screen takes that band's colors", T7, lambda: rolling(G, A, i, i + 1, T7, L))
    each(
        "favorites-copy",
        "A copy comes in: the small moon waxes",
        [0, 0.1, 0.25, 0.4, 0.55, 0.7, 0.85, 0.99],
        lambda m: favorites.favorites(P, 1, [(G, m), (P, None)], None, P),
    )
    each("volume", "Volume from 0 to 100", [0, 0.2, 0.4, 0.6, 0.8, 1.0], lambda m: volume(G, int(round(m * 100))))
    T8 = [0, 0.25, 0.3, 0.4, 0.5, 0.5667, 0.65, 0.8, 1.0, 1.2, 1.5, 2.0, 3.0]
    each(
        "message-fallen",
        "Something went wrong: the moon has come off its string",
        T8,
        lambda m: message(G, "This show didn't load", "May 8 1977", (("SELECT", "tries again"), ("STOP", "goes back")), t=m),
    )
    each(
        "message-work",
        "Busy: the bus is on its way, for as long as it takes",
        every(8, 1.0),
        lambda m: message(S.home(), "Time Machine", "", ((None, "Loading shows"), (None, "Almost there")), "work", m),
    )
    each(
        "message-set",
        "Good night: the moon sets and the lamp goes out",
        [0, 0.3, 0.6, 0.9, 1.2, 1.5, 1.8, 2.0],
        lambda m: message(G, "See you soon", "", ((None, "Shutting down"), (None, "Unplug when it goes dark")), "set", m),
    )
    each(
        "collecting",
        "First run: a moon for every band, lit when its shows are in",
        every(8, 1.0),
        lambda m: collecting(S.home(), 12000 + int(m) * 3111, S.BANDS[int(m) * 3][1], S.band_nights(), int(m) * 3, m),
    )
    T9 = [0.0333, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.7667, 0.8]
    add("art-open", "45 s without a control: the moon opens onto the art", T9, lambda: opening(G, "tiedye", T9))
    add("art-next", "A new song: the same from the middle of the screen", T9, lambda: opening(G, "rose", T9, at=(80.0, 64.0, 8.0)))
    T10 = [0, 0.0667, 0.1333, 0.2, 0.2667, 0.3333, 0.4, 0.45]
    add("art-close", "A control: the art closes into the moon", T10, lambda: opening(G, "tiedye", T10, back=True))
    each(
        "art-caption",
        "The song's name rises in 0.25 s, stays, and is gone after 6 s",
        [0, 0.0667, 0.1333, 0.2, 0.25, 3.0, 5.75, 5.8333, 5.9167, 6.0],
        lambda m: caption(program.make("rose", G).draw(6 + m), S.gd(track="Morning Dew", n=13, N=22, frac=0.05), motion.named(m)),
    )
    O = S.night("Osees", "Osees", (6, 2, 2019), "Levitation, Austin, TX", "Set Break", 9, 16, 0.5)  # a band without art or icon
    home = dict(
        tiedye=G,
        liquid=G,
        dish=S.ph(),
        drive=G,
        sea=K,
        works=S.gd(),
        feathers=K,
        rose=G,
        scales=K,
        scope=P,
        tunnel=K,
        kaleido=G,
        rays=G,
        donuts=P,
        art=O,
        bounce=O,
    )
    for k in program.SCENES:
        T11 = (
            every(8, 0.5, 6.0)
            if k not in ("tiedye", "bounce", "sea")
            else dict(
                tiedye=[4, 8, 9.4, 9.8, 10.2, 10.6, 11.0, 14.0], bounce=[14, 15, 15.9, 16.1, 16.4, 16.8, 17.4, 18.0], sea=every(8, 1.4, 9.0)
            )[k]
        )

        def scene(k=k, T11=T11):
            s = program.make(k, home[k], stops if k == "drive" else None)
            if k == "liquid":  # paint has a past: every picture in between has to be drawn
                pics = [s.draw(6 + f / FPS) for f in range(int((T11[-1] - 6) * FPS) + 1)]
                return [pics[int(round((m - 6) * FPS))] for m in T11]
            return [s.draw(m) for m in T11]

        add(f"scene-{k}", program.NAMES[k], T11, scene)
        if k in ("art", "bounce") and gallery._artpack():  # and the drawings that come with the app, where the app is at hand
            for band, st in (("dead", G), ("gizzard", K)):
                each(
                    f"scene-{k}-{band}",
                    f"{program.NAMES[k]}, with the app's own art pack",
                    T11,
                    lambda m, st=st, s={}, k=k: s.setdefault(k, program.make(k, st)).draw(m),
                )
    heart = S.night("Phish", "Phish", (12, 31, 1995), "Madison Square Garden, New York, NY", "Auld Lang Syne", 14, 22, 0.3, kept=True)
    add(
        "scene-tiedye-heart",
        "Tie-dye for a show that is a favorite: it starts with the heart",
        [0.5, 2, 4, 6, 8],
        lambda: [program.make("tiedye", heart).draw(m) for m in (0.5, 2, 4, 6, 8)],
    )
    return out
