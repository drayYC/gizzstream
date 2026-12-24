"""How everything moves between two screens or two states: the Dial, the sign, the lamp, a list, the art. Drawing nothing itself, except for
the Dial, whose moves hang together. The flight has a file of its own, trip.py."""

import math

import numpy as np

from .core import ease, FPS, out_back, out_cubic
from .dial import dial, years_of
from .letters import MON
from .night import Night
from .record import SPIN


class Dialer:
    """Turns knobs and draws what the panel shows. Time is counted in twentieths of a second; frame() moves it on by one picture."""

    ROLL, SPIN_, DRIVE, LAMP, REST = 5, 8, 9, 6, 4  # REST: the moon turns over once the knob has been still this long

    def __init__(self, shows, date):
        self.s, self.t = shows, 0
        self.now = self._state(date)
        self.old, self.at, self.hot, self.dir = self.now, -99, None, 1
        self.x = None
        self.tried = -99
        self.face = self.now["st"]  # the show whose record is on the moon

    def _state(self, date):
        v = self.s.view(date)
        st = Night(v)
        line, at = years_of(self.s.counts)
        return dict(
            st=st,
            on=tuple(date) in self.s.by,
            days=self.s.days(date[0], date[2]),
            x=min(151.0, max(9.0, at.get(date[2], 80.0))),
            year=date[2] in self.s.counts,
        )

    def turn(self, date, hot):
        """A knob clicks to a new date. hot: 0 Month, 1 Day, 2 Year."""
        self.x = self._bus()
        self.old, self.now = self.now, self._state(date)
        a, b = self.old["st"].v.date, self.now["st"].v.date
        self.dir = 1 if (b[2], b[0], b[1]) >= (a[2], a[0], a[1]) else -1
        self.at, self.hot = self.t, hot

    def blink(self):
        """SELECT where there is nothing to play: the lamp tries twice, and stays off."""
        self.tried = self.t

    def _bus(self):
        k = min(1.0, (self.t - self.at + 1) / self.DRIVE)
        a = self.old["x"] if self.x is None else self.x
        return a + (self.now["x"] - a) * out_cubic(k)

    def frame(self, dt=20 / FPS, **more):
        i = self.t - self.at
        o, n, st = self.old, self.now, self.now["st"]
        v = st.v
        kw = {}
        a, b = o["st"].v.date, v.date
        if i < self.ROLL and self.hot is not None and a != b:
            old = (MON[a[0] - 1], str(a[1]), str(a[2]))[self.hot]
            if old != (MON[b[0] - 1], str(b[1]), str(b[2]))[self.hot]:
                kw["roll"] = (old, out_back((i + 1) / self.ROLL, 1.1), self.dir)
        lit = 1.0 if n["on"] else 0.0
        if i < self.LAMP and o["on"] != n["on"]:
            f = ease((i + 1) / self.LAMP)
            lit = f if n["on"] else 1 - f
        if 0 <= self.t - self.tried < 9:
            lit = max(lit, round(0.6 * abs(math.sin((self.t - self.tried + 1) / 10 * math.pi * 2)) * 12) / 12)
        ros, sx = self.face.ros, 1.0
        if (
            self.face is not st and i >= self.REST
        ):  # the moon turns over to the new show's face. A fast spin of the knob turns it once, at the end
            p = min(1.0, (i - self.REST + 1) / self.SPIN_)
            if n["on"] and o["on"]:
                sx = math.cos(math.pi * p)
            ros = self.face.ros if p < 0.5 else st.ros
            if p >= 1:
                self.face = st
        sky = None
        if i < self.SPIN_ and o is not n and not np.array_equal(o["st"].R, st.R):
            f = ease((i + 1) / self.SPIN_)
            sky = o["st"].lamp * (1 - f) + st.lamp * f
        va = 1.0 if i > 8 or self.hot is None else round(max(0.0, (i - 4) / 4) * 8) / 8  # the venue waits until the knob rests
        page = int(max(0, i - 8) / 56)  # a very long hall turns over every 2.8 seconds
        say = (
            None
            if n["on"]
            else (f"No shows in {v.date[2]}", "Turn YEAR for more") if not n["year"] else ("No show this date", "Press DAY for the next")
        )
        say = more.pop("say_over", None) or say  # a notice
        img = dial(
            st,
            n["days"],
            self.s.counts,
            hot=self.hot,
            lit=lit,
            rot=self.t / 20 * SPIN,
            ros=ros,
            sx=sx,
            sky=sky,
            va=va,
            say=say,
            face=-1 if self.dir < 0 else 1,
            bus_x=self._bus(),
            page=page,
            **kw,
            **more,
        )
        self.t += dt
        return img

    def run(self, n):
        return [self.frame() for _ in range(n)]


# ------------------------------------------------------------------ the other screens, as numbers. s: seconds since the move began
FIRST, NEXT = 3.5, 2.8  # when the sign on Playing turns for the first time, and how long every line then stays
PAGE = 5.0  # how long each page of a song's name stays, when it needs more than one
LAMP = 0.3  # seconds for the lamp to go down or come up
OPEN, CLOSE = 0.8, 0.45  # seconds for the art to open and to close
NAME, RISE = 6.0, 0.25  # how long a song's name stays over the art, and how long it takes to rise or sink


def sign(s, lines):
    """(turn, flip) for playing(), s seconds after the screen came up. lines: how many the sign has to say."""
    turn = max(0, int((s - FIRST) // NEXT) + 1) if lines > 1 else 0
    return turn, out_cubic(min(1.0, (s - FIRST - (turn - 1) * NEXT + 0.05) / 0.35)) if turn else 1.0


def page(s):
    """page for playing(). It only matters for a name that needs more than one: a whole show in one file, or a very long medley."""
    return int(max(0.0, s) // PAGE)


def notice(s):
    """flip for a notice on the sign: it turns in 0.2 s."""
    return out_cubic(min(1.0, (s + 0.034) / 0.2))


def lamp(was, want, s):
    """The lamp on its way from one brightness to another, in steps of a 24th, so that what is drawn for one can be used again."""
    return want if s >= LAMP else round((was + (want - was) * ease(s / LAMP)) * 24) / 24


def roll(at, to, dt):
    """Where a list's highlight is one picture later: it covers what is left of the way at 17 a second. A fast spin never waits for it."""
    return float(to) if abs(to - at) < 0.02 else at + (to - at) * (1 - math.exp(-17 * max(dt, 1 / FPS)))


def opening(s):
    """(how far, how far the record has turned) for record.through() while a picture opens onto the next. At 1 it is there."""
    p = min(1.0, (s + 1 / FPS) / OPEN)
    return p, p * 0.8


def closing(s):
    """The same for the way back to Playing. It uses the first 72 of 100 parts of the move, so it is quick. At 0 it is done."""
    q = min(1.0, s / CLOSE)
    return 0.72 * (1 - q), -q * 0.5


def named(s):
    """How far a song's name has risen over the art, s seconds into the song. 0 again from 6 s on."""
    return out_cubic(min(1.0, max(0.0, s) / RISE, max(0.0, NAME - s) / RISE))
