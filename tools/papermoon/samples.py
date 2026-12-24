"""Every screen the box can show, by the name it has in docs/UI.md, drawn with the same sample data as today's reference pictures."""

import collections
import json
from pathlib import Path

from timemachine.ui.papermoon import favorites, program
from timemachine.ui.papermoon.adapter import face
from timemachine.ui.papermoon.core import FPS
from timemachine.ui.papermoon.dial import dial
from timemachine.ui.papermoon.lists import rows
from timemachine.ui.papermoon.messages import caption, collecting, info, message, qr, volume
from timemachine.ui.papermoon.motion import Dialer
from timemachine.ui.papermoon.night import gel_for, Night, View
from timemachine.ui.papermoon.playing import playing
from timemachine.ui.papermoon.record import MR, MX, MY, through
from timemachine.ui.papermoon.trip import hold, travel, Trip

NAMES = {
    "GratefulDead": "Grateful Dead",
    "DarkStarOrchestra": "DSO",
    "Ratdog": "RatDog",
    "PhilLeshAndFriends": "Phil Lesh And Friends",
    "JerryGarciaBand": "Jerry Garcia Band",
    "BobWeir": "Bob Weir",
    "Furthur": "Furthur",
    "DeadAndCompany": "Dead & Co",
    "TheDead": "The Dead",
    "TheOtherOnes": "The Other Ones",
    "TimeMachine": "All bands",
}
DATA = Path(__file__).resolve().parent / "data"


class Shows:
    """The shows of one band, or of all of them."""

    def __init__(self, code, rows):
        self.code, self.name = code, NAMES.get(code, code)
        self.by = collections.OrderedDict()
        for c, d, v in sorted(rows, key=lambda r: (r[1][2], r[1][0], r[1][1])):
            self.by.setdefault(tuple(d), []).append((c, v))
        self.dates = list(self.by)
        self.counts = collections.Counter(d[2] for d in self.dates)

    def days(self, m, y):
        return {d[1] for d in self.dates if d[0] == m and d[2] == y}

    def view(self, date, **k):
        rows = self.by.get(tuple(date))
        bands = len({c for c, _ in rows}) if rows else 1
        return View(
            self.name,
            self.code if self.code != "TimeMachine" or not rows else rows[0][0],
            tuple(date),
            rows[0][1] if rows else "",
            bands=bands,
            tapes=k.pop("tapes", 1 + (date[0] * 7 + date[1] * 3 + date[2]) % 11 if bands == 1 else 1),
            **k,
        )

    def year(self, date, step):
        """One click of Year: the next year with a show, on the first show at or after this month and day."""
        years = sorted(self.counts)
        i = years.index(date[2]) + step if date[2] in years else 0
        y = years[max(0, min(len(years) - 1, i))]
        later = [d for d in self.dates if d[2] == y and (d[0], d[1]) >= (date[0], date[1])]
        return later[0] if later else [d for d in self.dates if d[2] == y][-1]


def rows_of(code=None):
    return [r for r in json.load(open(DATA / "shows.json")) if code in (None, r[0])]


def load(code=None):
    return Shows(code or "TimeMachine", rows_of(code))


YEARS = {
    1965: 5,
    1966: 20,
    1967: 60,
    1968: 140,
    1969: 145,
    1970: 142,
    1971: 110,
    1972: 90,
    1973: 80,
    1974: 40,
    1976: 45,
    1977: 60,
    1978: 85,
    1979: 82,
    1980: 75,
    1981: 72,
    1982: 68,
    1983: 62,
    1984: 66,
    1985: 72,
    1986: 48,
    1987: 85,
    1988: 75,
    1989: 73,
    1990: 80,
    1991: 78,
    1992: 57,
    1993: 84,
    1994: 84,
    1995: 47,
}
ALL_YEARS = {
    1965: 8,
    1966: 30,
    1967: 90,
    1968: 210,
    1969: 260,
    1970: 300,
    1971: 240,
    1972: 170,
    1973: 150,
    1974: 70,
    1976: 85,
    1977: 120,
    1978: 140,
    1979: 130,
    1980: 110,
    1985: 95,
    1986: 88,
    1987: 104,
    1988: 92,
    1989: 99,
    1990: 60,
    1995: 75,
    2000: 20,
    2005: 35,
    2010: 12,
    2015: 40,
    2019: 90,
    2022: 130,
    2024: 160,
}
MAY77 = {1, 3, 4, 5, 7, 8, 9, 11, 12, 13, 15, 17, 18, 19, 21, 22, 25, 26, 28}
BANDS = [tuple(b) for b in json.load(open(DATA / "bands.json"))]
_night = {}


def night(*a, **k):
    key = repr((a, k))
    if key not in _night:
        _night[key] = Night(View(*a, **k))
    return _night[key]


def gd(
    date=(5, 8, 1977),
    venue="Barton Hall, Cornell University, Ithaca, NY",
    track="Playing in the Band > Uncle John's Band > Morning Dew",
    n=12,
    N=22,
    frac=0.3,
    kind="sbd",
    tapes=9,
    **k,
):
    return night("Grateful Dead", "GratefulDead", date, venue, track, n, N, frac, kind, tapes=tapes, **k)


def kg(**k):
    return night(
        "King Gizzard",
        "KingGizzardAndTheLizardWizard",
        (8, 16, 2024),
        "Forest Hills Stadium, Queens, NY",
        "The Dripping Tap",
        3,
        14,
        0.55,
        "",
        "Living Room + Kitchen",
        **k,
    )


def ph():
    return night("Phish", "Phish", (12, 31, 1995), "Madison Square Garden, New York, NY", "Track 7", 7, 19, 0.8, "", "Master Bedroom")


def home():
    """The box itself, before a band is chosen and for "All bands"."""
    return night("Time Machine", "TimeMachine", (12, 25, 2026), "")


def band_nights():
    """Every band's face, for the artist list and for the first run."""
    for c, n, y in BANDS:
        if c not in _night:
            _night[c] = Night(face(n, c, y))
    return [_night[c] for c, _, _ in BANDS]


MENU = [
    ("Random show", "Surprise me", ""),
    ("This day", "Dec 23: 6 shows", ""),
    ("Favorites", "12 shows", ""),
    ("Artist", "Grateful Dead", ""),
    ("Tapes", "9 for May 8 1977", ""),
    ("Speaker", "Living Room + Kitchen", ""),
    ("Volume", "Headphone jack: 80", ""),
    ("Tour mode", "Off: stop at the end", ""),
    ("Settings", "Wi-Fi, update, power", ""),
    ("Back", "Back to the music", ""),
]
SETTINGS = [
    ("Visuals", "Full-screen art: on", ""),
    ("Wi-Fi", "Set up a network", ""),
    ("Info", "Address and version", ""),
    ("Update", "Get the latest version", ""),
    ("Restart", "Back in about a minute", ""),
    ("Shut down", "Turn off safely", ""),
    ("Back", "", ""),
]


def artists():
    names = (
        [("All bands", "", "", home())]
        + sorted(
            ((n, "", "on" if c == "GratefulDead" else "", s) for (c, n, _), s in zip(BANDS, band_nights())), key=lambda r: r[0].casefold()
        )
        + [("Back", "", "", home())]
    )
    return [r[:3] for r in names], [r[3] for r in names]


THIS_DAY = [
    ("Grateful Dead", "1970  Winterland, San Francisco, CA", ""),
    ("Karl Denson's Tiny Universe", "2006  Great American Music Hall, San Francisco, CA", ""),
    ("Phish", "1994  Philadelphia Civic Center, Philadelphia, PA", ""),
    ("Ween", "2003  The tape doesn't say where", ""),
    ("Back", "", ""),
]


def dress(rows_):
    by = {n: s for (c, n, _), s in zip(BANDS, band_nights())}
    return [by.get(r[0], home()) for r in rows_]


TAPES = [
    ("Soundboard", (5.0, "12 reviews"), "on"),
    ("Matrix", (3.5, "4 reviews"), ""),
    ("Audience", (0.0, "2 reviews"), ""),
    ("Recording", "Not rated  137684.sirmick", ""),
    ("FM broadcast", (4.0, "7 reviews"), ""),
    ("Back", "", ""),
]
# more than one tape of a kind: they are numbered, so that no two rows look the same
TEN = [
    ("Soundboard 1", "miller.97065.sbeok.flac16", "on"),
    ("Soundboard 2", "hicks.4982.sbeok.shnf", ""),
    ("Audience 1", "vernon.9999.sbeok.shnf", ""),
    ("Matrix 1", "seamons.91237.flac16", ""),
    ("Audience 2", "wagner.18109.sbeok.shnf", ""),
    ("Audience 3", "moore.89174.flac16", ""),
    ("Matrix 2", "hansokolow.79752.flac24", ""),
    ("Recording", "137684.sirmick", ""),
    ("Soundboard 3", "bertha.108.shnf", ""),
    ("FM broadcast", "tobin.6317.sbeok.shnf", ""),
    ("Back", "", ""),
]
SPEAKERS = [
    ("This box", "", ""),
    ("Living Room", "", "on"),
    ("Master Bedroom", "", ""),
    ("Living Room + Kitchen", "", ""),
    ("Search again", "", ""),
    ("Back", "", ""),
]


def _art(kind, st, t):
    """A full-screen scene, t seconds in."""
    return program.make(kind, st).draw(t)


def screens():
    """name -> (what it is, a function that draws it)."""
    G, K, P, B = gd(), kg(), ph(), home()
    KEYS = (("SELECT", "tries again"), ("STOP", "goes back"))
    d = {}

    def add(name, what, f):
        d[name] = (what, f)

    add(
        "S01-boot-wifi",
        "Starting",
        lambda: message(B, "Time Machine", "", ((None, "Connecting to Wi-Fi"), (None, "This can take a minute")), "work", 0.5),
    )
    add(
        "S01b-boot-wifi-slow",
        "Starting, no answer yet",
        lambda: message(B, "Time Machine", "", ((None, "Still looking for Wi-Fi"), (None, "Check that the router is on")), "work", 1.4),
    )
    add("S02-loading", "Loading", lambda: message(B, "Time Machine", "", ((None, "Loading shows"), (None, "Almost there")), "work", 2.2))
    eight = [
        n
        for n, b in zip(band_nights(), BANDS)
        if b[0]
        in ("GratefulDead", "Phish", "KingGizzardAndTheLizardWizard", "BillyStrings", "Ween", "JerryGarciaBand", "WidespreadPanic", "Osees")
    ]
    add("S03-collecting", "First run, 8 bands", lambda: collecting(B, 23412, "Widespread Panic", eight, 6, 0.5))
    add("S03b-collecting-many", "First run, 26 bands", lambda: collecting(B, 48210, BANDS[12][1], band_nights(), 12, 0.5))
    add("S03c-collecting-many-start", "First run, just begun", lambda: collecting(B, 1203, "Grateful Dead", band_nights(), 0, 0.5))
    add(
        "S04a-dial-first-run",
        "First time on the Dial",
        lambda: dial(G, MAY77, YEARS, say=("Turn MONTH, DAY and YEAR", "Press SELECT to play")),
    )
    add("S04b-dial", "The Dial", lambda: dial(G, MAY77, YEARS, hot=1))
    add(
        "S04b2-dial-rolling",
        "Turning Day",
        lambda: dial(gd((5, 9, 1977), "Buffalo Memorial Auditorium, Buffalo, NY"), MAY77, YEARS, hot=1, roll=("8", 0.5, 1), say=("", "")),
    )
    add(
        "S04c-dial-noshow",
        "No show that day",
        lambda: dial(gd((5, 6, 1977), ""), MAY77, YEARS, hot=1, lit=0.0, say=("No show this date", "Press DAY for the next")),
    )
    add(
        "S04d-dial-noyear",
        "No shows that year",
        lambda: dial(
            night("The Other Ones", "TheOtherOnes", (6, 6, 2001), ""),
            set(),
            {1998: 24, 2000: 24, 2002: 21},
            hot=2,
            lit=0.0,
            say=("No shows in 2001", "Turn YEAR for more"),
        ),
    )
    add(
        "S04e-dial-while-playing",
        "Dialing while music plays",
        lambda: dial(
            gd((12, 31, 1978), "Winterland, San Francisco, CA", tapes=6),
            {2, 12, 15, 16, 17, 19, 21, 22, 27, 28, 29, 30, 31},
            YEARS,
            hot=0,
            now=G,
        ),
    )
    add(
        "S04f-dial-today",
        "Today in history",
        lambda: dial(
            gd((12, 23, 1970), "Winterland, San Francisco, CA", tapes=4),
            {5, 12, 21, 22, 23, 26, 27, 28, 31},
            YEARS,
            hot=2,
            label="Today in history",
        ),
    )
    add(
        "S04g-dial-all-bands",
        "All bands",
        lambda: dial(
            night("All bands", "TimeMachine", (7, 4, 1986), "Rich Stadium, Orchard Park, NY"), set(range(1, 32)), ALL_YEARS, hot=1
        ),
    )
    add(
        "S04h-dial-two-bands",
        "Two bands that day",
        lambda: dial(
            night("All bands", "TimeMachine", (7, 4, 1989), "Rich Stadium, Orchard Park, NY", bands=2), set(range(1, 32)), ALL_YEARS, hot=1
        ),
    )
    add("S15-dial-year-range", "A range of years", lambda: dial(G, MAY77, YEARS, hot=2, year="1977\u201379"))
    add("S05-travel", "Traveling", lambda: travel(G, 0.62)[0])
    add("S09-travel-random", "Random show", lambda: travel(K, 0.72, label="Random show")[0])
    add("S06a-playing", "Playing", lambda: playing(G, 4.0))
    add("S06b-playing-sonos", "Playing on Sonos", lambda: playing(K, 4.0, turn=len(K.turns) - 1))
    add("S06c-playing-generic", "Songs without names", lambda: playing(P, 4.0))
    add(
        "S06d-playing-noband",
        "A band nobody drew for",
        lambda: playing(night("Osees", "Osees", (6, 2, 2019), "Levitation, Austin, TX", "Set Break", 9, 16, 0.5), 4.0),
    )
    add("S06e-seek", "Seeking", lambda: playing(K, 4.0, notice="+30 sec", foot="12:41 of 18:02", frac=0.70))
    add(
        "S06f-offline",
        "The internet dropped",
        lambda: playing(
            night("Widespread Panic", "WidespreadPanic", (4, 18, 1998), "", "Chilly Water", 3, 24, 0.1, offline=True),
            4.0,
            notice="Offline. Waiting.",
        ),
    )
    add("S06g-hold", "Holding a button", lambda: hold(playing(G, 4.0), G, "Random show", 0.6))
    add("S07a-paused", "Paused", lambda: playing(K, 4.0, notice="Paused", lamp=0.38))
    add("S07b-stopped", "Stopped", lambda: playing(G, 4.0, notice="Stopped", lamp=0.0, foot="PLAY starts over", frac=0, n=1))
    add(
        "S07c-ended",
        "The end of the show",
        lambda: playing(P, 4.0, notice="The end", lamp=0.0, foot="PLAY to hear it again", frac=1, n=P.v.N),
    )
    add("S08-tape-list", "Ten tapes of one date", lambda: rows(G, TEN, 2))
    add("S08b-tape-list-stars", "Half stars", lambda: rows(G, TAPES, 1))
    add("S08c-tape-list-stars-5sel", "Five stars", lambda: rows(G, TAPES, 0))
    add("S08d-tape-list-stars-0sel", "No stars", lambda: rows(G, TAPES, 2))
    add("S08e-tape-list-unrated", "A tape with no rating", lambda: rows(G, TAPES, 3))
    add("S10a-menu", "Menu", lambda: rows(G, MENU, 0))
    add("S10b-menu-scrolled", "Menu, further down", lambda: rows(G, MENU, 5))
    add("S10c-menu-end", "Menu, the end", lambda: rows(G, MENU, 9))
    add("S10d-settings", "Settings", lambda: rows(G, SETTINGS, 1))
    A, L = artists()
    add("S11a-artist", "Artists", lambda: rows(G, A, [r[0] for r in A].index("Grateful Dead"), L))
    add("S11b-artist-scrolled", "Artists, further down", lambda: rows(G, A, [r[0] for r in A].index("Karl Denson's Tiny Universe"), L))
    add(
        "S11c-switching",
        "Changing band",
        lambda: message(K, "King Gizzard", "", ((None, "Getting their shows"), (None, "Back in a few seconds")), "work", 0.35),
    )
    add("S22a-this-day", "This day", lambda: rows(G, THIS_DAY, 0, dress(THIS_DAY)))
    add("S22b-this-day-scrolled", "This day, another band", lambda: rows(G, THIS_DAY, 1, dress(THIS_DAY)))
    add(
        "S24a-band-pick",
        "Which band?",
        lambda: rows(
            G,
            [("Grateful Dead", "3 tapes", ""), ("Phish", "1 tape", ""), ("Back", "", "")],
            0,
            dress([("Grateful Dead",), ("Phish",), ("Back",)]),
        ),
    )
    add(
        "S16a-speaker-searching",
        "Looking for speakers",
        lambda: rows(G, [("This box", "Headphone jack", "on"), ("Living Room", "", ""), ("Looking...", "", "dim"), ("Back", "", "")], 1),
    )
    add("S16b-speaker", "Speakers", lambda: rows(G, SPEAKERS, 3))
    add(
        "S16c-speaker-none",
        "No Sonos found",
        lambda: rows(
            G, [("This box", "Headphone jack", "on"), ("No Sonos found", "", "dim"), ("Search again", "", ""), ("Back", "", "")], 2
        ),
    )
    add(
        "S16d-speaker-set",
        "Speaker changed",
        lambda: message(G, "Speaker changed", "", ((None, "Living Room + Kitchen"), (None, "The music plays there now")), "up", 2),
    )
    add("S23a-volume", "Volume", lambda: volume(G, 80))
    add("S23b-volume-zero", "Volume at zero", lambda: volume(G, 0))
    add(
        "S12-info",
        "Info",
        lambda: info(
            G,
            (
                ("Wi-Fi", "Ensor Home 5G"),
                ("Address", "192.168.1.42"),
                ("Version", "gizzstream 2.0 (7669dfe)"),
                ("Hardware", "dc:a6:32:4f:19:0b"),
            ),
        ),
    )
    add(
        "S13a-confirm-shutdown",
        "Shut down?",
        lambda: rows(G, [("Cancel", "", ""), ("Shut down", "", "")], 0, head=("Shut down?", "The music will stop."), top_room=46),
    )
    add(
        "S13b-confirm-restart",
        "Restart?",
        lambda: rows(G, [("Cancel", "", ""), ("Restart", "", "")], 1, head=("Restart?", "Back in about a minute."), top_room=46),
    )
    add(
        "S13e-confirm-wifi",
        "Set up Wi-Fi?",
        lambda: rows(G, [("Cancel", "", ""), ("Set up", "", "")], 0, head=("Set up Wi-Fi?", "The music stops while you do."), top_room=46),
    )
    add(
        "S13c-shutting-down",
        "Shutting down",
        lambda: message(G, "See you soon", "", ((None, "Shutting down"), (None, "Unplug when it goes dark")), "set", 1.1),
    )
    add(
        "S13d-restarting",
        "Restarting",
        lambda: message(G, "Be right back", "", ((None, "Restarting"), (None, "Back in about a minute")), "set", 0.7),
    )
    add(
        "S17-sonos-missing",
        "The speaker is gone",
        lambda: message(G, "Can't find the speaker", "", ((None, "Living Room"), (None, "Playing on this box instead"))),
    )
    add("S18-fetch-failed", "The show didn't load", lambda: message(G, "This show didn't load", "May 8 1977", KEYS))
    add("S19-no-wifi", "Wi-Fi dropped", lambda: message(G, "Lost the Wi-Fi", "Trying again. The music comes back on its own."))
    add("S20a-ambient", "Full-screen art", lambda: _art("tiedye", G, 6.0))
    add(
        "S20b-ambient-title",
        "The song changes over the art",
        lambda: caption(_art("rose", gd(track="Morning Dew", n=13, N=22, frac=0.05), 3.0), gd(track="Morning Dew", n=13, N=22, frac=0.05)),
    )
    add("S20c-ambient-gizz", "Another band's art", lambda: _art("tunnel", K, 9.0))
    kg9 = night(
        "King Gizzard",
        "KingGizzardAndTheLizardWizard",
        (9, 14, 2024),
        "Forest Hills Stadium, Queens, NY",
        "The Dripping Tap",
        3,
        14,
        0.55,
        "",
        "Living Room + Kitchen",
        kept=True,
    )
    karl = night("Karl Denson's Tiny Universe", "KarlDensonsTinyUniverse", (5, 8, 2009), "Belly Up, Solana Beach, CA", tapes=1, kept=True)
    panic = night("Widespread Panic", "WidespreadPanic", (4, 18, 1998), "Fox Theatre, Atlanta, GA", tapes=9, kept=True)
    kdays, kyears = {1, 3, 4, 5, 7, 8, 9, 12, 14, 16, 17, 18, 20, 21, 24, 25, 27}, {
        2000: 3,
        2003: 6,
        2006: 10,
        2009: 8,
        2012: 8,
        2016: 5,
        2019: 7,
        2023: 4,
    }
    pdays, pyears = {3, 4, 17, 18, 19}, {1990: 4, 1992: 9, 1993: 11, 1994: 12, 1995: 8, 1998: 12, 2001: 6, 2006: 4, 2015: 3}
    copy = "Copying it to this box."
    add("S25a-playing-heart", "Playing a favorite", lambda: playing(kg9, 4.0))
    add("S25b-dial-heart", "A favorite on the Dial", lambda: dial(karl, kdays, kyears, hot=1))
    add("S25c-dial-heart-tapes", "A favorite with nine tapes", lambda: dial(panic, pdays, pyears, hot=1))
    add("S25d-favorites", "Favorites", lambda: favorites.favorites(P, 2, [(G, None), (P, None), (kg9, None)], (P, True), P))
    add(
        "S25e-favorites-status",
        "A copy on its way",
        lambda: favorites.favorites(P, 1, [(G, 0.4), (P, "Card is full"), (kg9, "Streams only")], None, P),
    )
    add(
        "S25e2-favorites-full",
        "The card is full",
        lambda: favorites.favorites(P, 2, [(G, 0.4), (P, "Card is full"), (kg9, "Streams only")], None, P),
    )
    add("S25f-favorites-empty", "No favorites yet", lambda: favorites.favorites(G, 0, [], (G, False)))
    add("S25g-favorite-added", "Keeping a show", lambda: favorites.saving_playing(G, 0.8, 4.0, copy))
    add("S25g2-favorite-added-dial", "Keeping a show from the Dial", lambda: favorites.saving_dial(G, 0.8, MAY77, YEARS, copy, hot=1))
    add("S25g3-favorite-failed", "It couldn't be kept", lambda: playing(G, 4.0, notice="Couldn't add it"))
    add(
        "S25h-favorite-remove",
        "Remove it?",
        lambda: rows(G, [("Cancel", "", ""), ("Remove", "", "")], 0, head=("Remove it?", "Deletes the copy on this box."), top_room=46),
    )
    add("S25i-hold-save", "Holding YEAR", lambda: hold(dial(G, MAY77, YEARS, hot=2), G, "Save show", 0.6))
    add("S25j-hold-remove", "Holding YEAR on a favorite", lambda: hold(playing(kg9, 4.0), kg9, "Remove show", 0.6))
    add("S21a-setup-qr", "Wi-Fi setup", lambda: qr(B, json.load(open(DATA / "qr.json")), "Scan with your phone"))
    add(
        "S21b-setup-text",
        "Or by hand",
        lambda: message(
            B,
            "Join this Wi-Fi",
            "",
            ((None, "On your phone, join"), ("TimeMachine-AB12", ""), (None, "Then a page opens by itself")),
            "up",
            1,
        ),
    )
    add("S21c-setup-qr-menu", "From the menu", lambda: qr(B, json.load(open(DATA / "qr.json")), "Press STOP to go back"))
    add("S21d-setup-phone", "Phone connected", lambda: message(B, "Pick your Wi-Fi", "on the phone", (), "up", 1))
    add(
        "S21e-setup-joining",
        "Joining",
        lambda: message(B, "Joining your Wi-Fi", "", ((None, "HomeNet"), (None, "About 30 seconds")), "work", 0.6),
    )
    add("S21f-setup-joined", "Joined", lambda: message(B, "Joined your Wi-Fi", "", ((None, "HomeNet"),), "up", 1))
    add(
        "S21g-setup-failed",
        "Wrong password",
        lambda: message(B, "Couldn't join the Wi-Fi", "", ((None, "HomeNet"), (None, "Check the password on your phone"))),
    )
    add("S21h-setup-refused", "Setup couldn't start", lambda: message(B, "Couldn't start Wi-Fi setup", "Run install_service.sh once"))
    add("S21i-setup-leaving", "Going back", lambda: message(B, "Reconnecting", "", ((None, "About 30 seconds"),), "work", 0.3))
    add(
        "S21j-setup-trying",
        "Trying the saved network",
        lambda: message(B, "Trying saved Wi-Fi", "", ((None, "About 30 seconds"),), "work", 2.4),
    )
    add("S21k-setup-cable", "A cable is in the way", lambda: message(B, "Couldn't start Wi-Fi setup", "Unplug the network cable first"))
    return d


def more():
    """What the app can show that has no number of its own in docs/UI.md, and (L) the places kept for later features."""
    G, K, B = gd(), kg(), home()
    d = {}

    def add(name, what, f):
        d[name] = (what, f)

    say = lambda name, what, title, lines, moon, t=1.0, small="", st=G: add(
        name, what, lambda: message(st, title, small, tuple((None, q) for q in lines), moon, t)
    )
    say("M01-update-checking", "Update: looking", "Update", ("Checking", "One moment"), "work", 0.5)
    say("M02-update-loading", "Update: loading and installing", "Update", ("Updating", "One moment"), "work", 1.4)
    say("M03-update-restarting", "Update: the program starts again", "Update", ("Restarting", "One moment"), "work", 2.2)
    say("M04-update-none", "Nothing to update", "Up to date", ("Press any button",), "up")
    say("M05-update-no-network", "Update: no network", "No network", ("Press any button",), "fallen", 9)
    say("M06-update-failed", "The update didn't work", "Update failed", ("Press any button",), "fallen", 9)
    say("M07-update-undone", "An update was undone at start", "The update was undone", ("The version from before is back.",), "fallen", 9)
    say("M08-speaker-failed", "The speaker didn't change", "Couldn't switch", ("Still playing on", "Living Room + Kitchen"), "fallen", 9)
    say("M09-restart-failed", "Restart refused", "Couldn't restart", ("Run install_service.sh once",), "fallen", 9)
    say("M10-shutdown-failed", "Shut down refused", "Couldn't shut down", ("Run install_service.sh once",), "fallen", 9)
    say("M11-switching-all", "Changing to all bands", "All bands", ("Getting their shows", "Back in a few seconds"), "work", 0.35, st=B)
    say("M12-setup-starting", "Wi-Fi setup begins", "Wi-Fi setup", ("Starting", "One moment"), "work", 0.5, st=B)
    say(
        "M13-setup-long-name",
        "A Wi-Fi name of 32 letters",
        "Joining your Wi-Fi",
        ("Blue House Guest Network 5G Barn", "About 30 seconds"),
        "work",
        0.6,
        st=B,
    )
    say(
        "M14-sonos-long-name",
        "A long room name",
        "Can't find the speaker",
        ("Living Room + Kitchen + Patio", "Playing on this box instead"),
        "fallen",
        9,
    )
    add(
        "M15-favorite-audience",
        "Keeping a show that can only be streamed",
        lambda: favorites.saving_playing(G, 0.8, 4.0, "Copying an audience tape for offline."),
    )
    add(
        "M16-favorite-streams",
        "Keeping a show with no copy to keep",
        lambda: favorites.saving_dial(G, 0.8, MAY77, YEARS, "This one streams only.", hot=1),
    )
    add("M17-favorite-failed-dial", "It couldn't be kept, on the Dial", lambda: dial(G, MAY77, YEARS, hot=1, say=("Couldn't add it", "")))
    add("M18-hold-screen-off", "Holding DAY", lambda: hold(playing(K, 4.0).copy(), K, "Screen off", 0.6))
    add("M19-hold-tape", "Holding SELECT", lambda: hold(dial(G, MAY77, YEARS, hot=1), G, "Pick a tape", 0.3))
    flac = night(
        "King Gizzard",
        "KingGizzardAndTheLizardWizard",
        (8, 16, 2024),
        "Forest Hills Stadium, Queens, NY",
        "The Dripping Tap",
        3,
        14,
        0.55,
        "",
        "Living Room",
        flac=True,
    )
    add("M20-playing-flac", "The room gets lossless files", lambda: playing(flac, 4.0, turn=len(flac.turns) - 1))
    saved = gd(saved=True, kept=True)
    add("M21-playing-saved", "Playing from the copy on this box", lambda: playing(saved, 4.0, turn=len(saved.turns) - 1))
    add("M22-playing-sixty", "More than forty songs: the strip is one line", lambda: playing(gd(n=31, N=62), 4.0))
    one = gd(
        (5, 10, 2024),
        "Northside Tavern, Atlanta, GA",
        "Tribute: A Celebration of The Allman Brothers Band Live at Northside Tavern / Atlanta, GA on 2024-05-10",
        1,
        1,
        kind="aud",
        tapes=1,
    )
    add("M23-playing-one-file", "A whole show in one file: its name turns over, this is the second page", lambda: playing(one, 5.0, page=1))
    add(
        "L01-songs",
        "Later: pick a song",
        lambda: rows(
            G,
            [
                ("Dark Star", "232 versions", ""),
                ("Morning Dew", "259 versions", ""),
                ("Playing in the Band", "581 versions", ""),
                ("Scarlet Begonias", "314 versions", ""),
                ("St. Stephen", "169 versions", ""),
                ("Back", "", ""),
            ],
            1,
        ),
    )
    versions = {
        1967: 6,
        1968: 12,
        1969: 14,
        1970: 13,
        1971: 8,
        1972: 17,
        1973: 14,
        1974: 14,
        1976: 9,
        1977: 14,
        1978: 9,
        1979: 5,
        1980: 5,
        1982: 7,
        1983: 6,
        1984: 9,
        1985: 10,
        1987: 13,
        1988: 11,
        1989: 9,
        1990: 10,
        1991: 9,
        1992: 7,
        1993: 7,
        1994: 9,
        1995: 8,
    }
    add(
        "L02-song-dial",
        "Later: Year turns through every version of it",
        lambda: dial(G, {8, 21}, versions, hot=2, label="Morning Dew", count="99 of 259"),
    )
    sets = gd(track="Scarlet Begonias > Fire on the Mountain", n=14, N=22, frac=0.2, sets=(1, 14, 22), part="Second set")
    add("L03-second-set", "Later: the sets are told apart along the foot, and the sign says when one begins", lambda: playing(sets, 4.0))
    return d


def jobs():
    """(name, function that draws picture i): everything that moves, at 30 pictures a second, for timing it on a box."""
    G, K, A = gd(), kg(), artists()
    other = gd((5, 9, 1977), "War Memorial Auditorium, Buffalo, NY")
    shows = [(tuple(d), v) for c, d, v in json.load(open(DATA / "shows.json")) if c == "GratefulDead" and d[2] == 1977]
    i0 = next(i for i, s in enumerate(shows) if s[0] == (5, 8, 1977))
    made = {}

    def once(k, f):
        if k not in made:
            made[k] = f()
        return made[k]

    trip = Trip(G, 2026, MAY77, YEARS)

    def click(i, hot):
        """The picture right after a click: a show nobody has drawn yet. It has to be up within 100 ms of the knob."""
        D = once("dialer", lambda: Dialer(load("GratefulDead"), (5, 8, 1977)))
        D.t, D.face = D.t + 12, D.now["st"]  # the knob had come to rest
        if hot == 1:
            j = once("from", lambda: D.s.dates.index((5, 8, 1977))) + 1 + i
            D.turn(D.s.dates[j], 1)
        else:
            years = sorted(D.s.counts)
            y = years[(i * 7) % len(years)]  # a jump that lands in another decade nearly every time
            D.turn(next(d for d in D.s.dates if d[2] == y), 2)
        return D.frame()

    def landing(i):
        t = once("land", lambda: Trip(G, 2026))
        once("the stage", lambda: t.prepare(0))
        return t.frame(24 + i * 2 / 3, 24)

    kept = [(G, 0.4), (ph(), None), (K, None)]
    pair = lambda: once("pair", lambda: (playing(G, 0.0), program.make("tiedye", G).draw(5.0)))
    under = lambda: once("under", lambda: program.make("tiedye", G).draw(5.0))
    out = [
        ("Dial, right after a Day click", lambda i: click(i, 1)),
        ("Dial, right after a Year click", lambda i: click(i, 2)),
        ("Dial, standing still", lambda i: dial(G, MAY77, YEARS, hot=1, rot=i / 20)),
        ("Dial, Day turning", lambda i: dial((G, other)[i // 5 % 2], MAY77, YEARS, hot=1, rot=i / 20, roll=("8", (i % 5 + 1) / 5, 1))),
        (
            "Dial, the bus driving",
            lambda i: dial(G, MAY77, YEARS, hot=2, rot=i / 20, bus_x=20 + i * 2.7, roll=("1976", (i % 5 + 1) / 5, 1)),
        ),
        ("Travel, taking off", lambda i: trip.frame(i * 2 / 3 % 24)),
        ("Travel, on the way", lambda i: trip.frame(30 + i * 2 / 3)),
        ("Travel, landing", landing),
        ("Playing", lambda i: playing(G, i / 20)),
        ("Playing, the sign turning", lambda i: playing(G, i / 20, turn=1 + i // 8, flip=(i % 8 + 1) / 8)),
        ("Playing, the lamp going down", lambda i: playing(G, 1.0, notice="Paused", lamp=round((1 - 0.62 * (i % 9 + 1) / 9) * 24) / 24)),
        ("Holding a button", lambda i: hold(playing(G, i / 20).copy(), G, "Random show", (i % 20) / 20)),
        ("Keeping a show", lambda i: (favorites.prepare(G), favorites.saving_playing(G, i % 60 / FPS, i / FPS))[1]),
        ("Menu, a knob turning", lambda i: rows(G, MENU, (i % 27) / 3)),
        ("Artists, a knob turning", lambda i: rows(G, A[0], (i % 81) / 3, A[1])),
        ("Favorites, a knob turning", lambda i: favorites.favorites(G, min(4.0, (i % 45) / 9), kept, (G, True))),
        ("Volume, a knob turning", lambda i: volume(G, (i * 5) % 105)),
        ("Collecting shows", lambda i: collecting(home(), 48210, "Phish", band_nights(), 12, i / FPS)),
        ("A message, the bus driving", lambda i: message(G, "Time Machine", "", ((None, "Loading shows"),), "work", i / 20)),
        (
            "A message, the moon falling",
            lambda i: message(
                G, "This show didn't load", "May 8 1977", (("SELECT", "tries again"), ("STOP", "goes back")), "fallen", i / FPS
            ),
        ),
        ("The record opening", lambda i: through(G, *pair(), (i % 24 + 1) / 25, MX, MY, MR)),
        ("The song's name over the art", lambda i: caption(under().copy(), G, (i % 8 + 1) / 8)),
    ]
    for k in program.SCENES:
        stops = shows[i0 : i0 + 8] if k == "drive" else None
        out.append((f"Art: {program.NAMES[k]}", lambda i, k=k, stops=stops: once(k, lambda: program.make(k, G, stops)).draw(6 + i / FPS)))
    return out


def ahead():
    """(name, function): work that is done once, on a thread of its own, before its picture is due."""
    G = gd()
    D = load("GratefulDead")
    fresh = lambda: Night(D.view(D.dates[len(D.dates) // 2]))
    out = [
        ("a show's stage and its first picture", lambda: playing(fresh(), 0.0)),
        ("the same with the pieces for the landing", lambda: Trip(fresh(), 2026).prepare(0)),
        ("the postmark of a saved show", lambda: favorites.postmark_mask(fresh())),
        ("the Dial in new colors", lambda: (gel_for.cache_clear(), Dialer(D, (5, 8, 1977)).frame())),
        ("the looks of 26 bands, all at once", lambda: [Night(face(n, c, y)) for c, n, y in BANDS]),
    ]
    for k in program.SCENES:
        out.append((f"scene: {program.NAMES[k]}", lambda k=k: program.make(k, G).draw(6.0)))
    return out
