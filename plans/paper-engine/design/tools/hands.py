"""Paper Moon under your own hands: the whole design, on the shows this box knows, driven by the box's real knobs and buttons.
It is silent and it saves nothing. The rules for every control are the app's own (docs/UI.md)."""

import argparse
import bisect
import collections
import datetime
import gc
import json
import os
import queue
import random
import select
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [p for p in (os.path.dirname(HERE), HERE) if p not in sys.path]
import mybox  # noqa: E402
import panel  # noqa: E402
from papermoon import favorites as fav  # noqa: E402
from papermoon import program  # noqa: E402
from papermoon import motion  # noqa: E402
from papermoon.core import FPS, H, W, to565  # noqa: E402
from papermoon.letters import MON  # noqa: E402
from papermoon.adapter import face  # noqa: E402
from papermoon.lists import Looks, rows  # noqa: E402
from papermoon.messages import caption, info, message, volume  # noqa: E402
from papermoon.motion import Dialer  # noqa: E402
from papermoon.night import Night, View  # noqa: E402
from papermoon.playing import playing  # noqa: E402
from papermoon.record import MR, MX, MY, through  # noqa: E402
from papermoon.trip import Trip, hold  # noqa: E402

HOT = {"month": 0, "day": 1, "year": 2}
IDLE = 30.0  # seconds until a menu closes, or the Dial goes back to the show that plays
SONG = 40.0  # seconds a song lasts in this test, so that you see what happens between two
KIND_NAMES = {"sbd": "Soundboard", "matrix": "Matrix", "aud": "Audience", "fm": "FM broadcast", "webcast": "Webcast"}


class Dates:
    """The date the three knobs dial, by the app's rules (DateModel in timemachine/ui/adapters.py): month and day stop at their ends, the
    year steps from one year with a show to the next, and the date always lands on a show."""

    LONG = (31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)

    def __init__(self, dates, start):
        self.all = sorted((y, m, d) for m, d, y in dates)
        self.on, self.years = set(self.all), sorted({d[0] for d in self.all})
        self.set(start)

    def set(self, date):
        self.y, self.m, self.d = date[2], date[0], date[1]

    @property
    def date(self):
        return (self.m, self.d, self.y)

    def _settle(self):
        self.d = min(self.d, self.LONG[self.m - 1])
        if (self.m, self.d) == (2, 29) and (self.y % 4 or not self.y % 100 and self.y % 400):
            self.d = 28

    def turn(self, part, steps):
        was = (self.y, self.m, self.d)
        if part == "month":
            self.m = min(max(self.m + steps, 1), 12)
        elif part == "day":
            self.d = min(max(self.d + steps, 1), 31)
        else:
            ys = self.years
            if steps > 0:
                i = bisect.bisect_right(ys, self.y)
                if i >= len(ys):
                    return
                self.y = ys[min(i + steps - 1, len(ys) - 1)]
            else:
                i = bisect.bisect_left(ys, self.y) - 1
                if i < 0:
                    return
                self.y = ys[max(i + steps + 1, 0)]
        self._settle()
        at = (self.y, self.m, self.d)
        if at == was or at in self.on:
            return
        between = lambda lo, hi: self.all[bisect.bisect_left(self.all, lo) : bisect.bisect_right(self.all, hi)]
        y, m, on = self.y, self.m, at > was
        if was[:2] == (y, m):
            month = between((y, m, 1), (y, m, 31))
            to = ([d for d in month if d > at][:1] if on else [d for d in month if d < at][-1:]) or [was]
        elif was[0] == y:
            to = (between((y, m, 1), (y, 12, 31))[:1] if on else between((y, 1, 1), (y, m, 31))[-1:]) or [was]
        else:
            year = between((y, 1, 1), (y, 12, 31))
            to = [d for d in year if d >= (y, m, 1)][:1] or year[-1:] or [at]
        self.y, self.m, self.d = to[0]

    def next_show(self):
        i = bisect.bisect_right(self.all, (self.y, self.m, self.d))
        self.y, self.m, self.d = self.all[i % len(self.all)]


class Shows:
    """The shows of one band, from this box's own lists, in the form the Dial wants."""

    def __init__(self, code, name, table, kept):
        self.code, self.name, self.table, self.kept = code, name, table, kept
        self.dates = sorted(table, key=lambda d: (d[2], d[0], d[1]))
        self.by = table
        self.counts = collections.Counter(d[2] for d in self.dates)
        self._days = {}
        for m, d, y in self.dates:
            self._days.setdefault((m, y), set()).add(d)

    def days(self, m, y):
        return self._days.get((m, y), set())

    def view(self, date, **k):
        s = self.table.get(tuple(date))
        return View(
            self.name,
            self.code,
            tuple(date),
            s["venue"] if s else "",
            tapes=s["tapes"] if s else 1,
            kept=(self.code, tuple(date)) in self.kept,
            **k,
        )


class Music:
    """What would be playing. A clock and a list of songs, no sound."""

    def __init__(self, st, songs):
        self.st, self.songs = st, songs
        self.n, self.at, self.state, self.since = 0, 0.0, "play", 0.0  # since: when this state began

    @property
    def title(self):
        return self.songs[self.n]

    def tick(self, dt):
        """True when a song ends and the next one starts."""
        if self.state != "play":
            return False
        self.at += dt
        if self.at < SONG:
            return False
        if self.n + 1 >= len(self.songs):
            self.state, self.at = "end", SONG
            return False
        self.n, self.at = self.n + 1, 0.0
        return True

    def skip(self, by):
        if by < 0 and self.at > 4:
            by += 1
        self.n, self.at = max(0, min(len(self.songs) - 1, self.n + by)), 0.0

    def view(self):
        v = self.st.v
        self.st.v = replace(v, track=self.title, n=self.n + 1, N=len(self.songs), frac=self.at / SONG)
        return self.st


class Hands:
    def __init__(self, repo, say=print, art_after=12.0):
        self.repo, self.say, self.art_after = repo, say, art_after
        self.bands, folder, trouble = mybox.read(repo)
        if not self.bands:
            raise SystemExit("I found no show lists on this box.")
        self.titles = mybox.titles(folder, repo)
        self.spare = json.load(open(os.path.join(HERE, "data", "songs.json")))
        self.kept, self.kept_at = [], {}
        self.vol, self.art_on, self.tour, self.room = 80, True, False, "This box"
        self.music, self.stack, self.held = None, [], None
        self.r = random.Random(77)
        self.pool, self.side = ThreadPoolExecutor(1), ThreadPoolExecutor(1)
        self.ahead = None  # the next scene, being made on a thread of its own
        self.waits = []  # seconds from a control to the picture that answers it
        first = "GratefulDead" if "GratefulDead" in self.bands else sorted(self.bands)[0]
        self.now = 0.0
        self.band(first, (5, 8, 1977))
        self.go(Dial(self))
        self.warm(lambda: Menu(self, self.screen).draw(self.now))

    def warm(self, job):
        """Do this on the side, so that what is likely to be asked for next is ready."""

        def quietly():
            try:
                job()
            except Exception:  # it is only a head start: the screen itself will say what is wrong
                pass

        self.side.submit(quietly)

    # ---- shows
    def band(self, code, date=None):
        self.code = code
        self.shows = Shows(code, mybox.name_of(code), self.bands[code], self.kept)
        date = tuple(date) if date and tuple(date) in self.shows.table else self.shows.dates[len(self.shows.dates) // 2]
        self.model = Dates(self.shows.dates, date)

    def date(self):
        return self.model.date

    def set_date(self, date):
        self.model.set(date)

    def night(self, code, date, **k):
        s = self.bands[code].get(tuple(date))
        kind = mybox.kind_of(s, self.repo) if s else ""
        return Night(
            View(
                mybox.name_of(code),
                code,
                tuple(date),
                s["venue"] if s else "",
                kind=kind,
                tapes=s["tapes"] if s else 1,
                kept=(code, tuple(date)) in self.kept,
                **k,
            )
        )

    def songs(self, code, date):
        s = self.bands[code].get(tuple(date))
        got = next((self.titles[i] for i in (s["ids"] if s else ()) if i in self.titles), None)
        if got:
            return got
        r = random.Random(hash((code, *date)) & 0xFFFF)
        return [r.choice(self.spare) for _ in range(r.randint(9, 22))]

    def start(self, code, date):
        """The show is loaded: it plays."""
        self.music = Music(self.night(code, date), self.songs(code, date))
        self.music.view()

    def is_kept(self, code, date):
        return (code, tuple(date)) in self.kept

    def keep(self, code, date):
        self.kept.insert(0, (code, tuple(date)))
        self.kept_at[code, tuple(date)] = self.now

    def drop(self, code, date):
        self.kept.remove((code, tuple(date)))

    def copy_state(self, key):
        """How the copy of a favorite stands: in this test it takes 40 seconds."""
        gone = self.now - self.kept_at.get(key, -99)
        ahead = [
            k for k in reversed(self.kept) if self.now - self.kept_at.get(k, -99) < 40 * (1 + [x for x in reversed(self.kept)].index(k))
        ]
        if gone >= 40 or key not in ahead:
            return None
        return min(0.99, max(0.01, gone / 40)) if ahead[0] == key else 0.0

    # ---- screens
    def go(self, screen):
        self.screen = screen
        self.last = self.now  # the time of the last control, for everything that closes by itself

    def back_to_music(self):
        """Playing if a show is loaded, else the Dial."""
        self.go(Playing(self) if self.music else Dial(self))

    def label(self, control):
        """The hold this control has on this screen, or None. Asked at every press, on the input's own thread."""
        return self.screen.label(control)

    def token(self):
        return id(self.screen)

    def event(self, e, at):
        """One event from the knobs, or from the keyboard."""
        self.last = self.now
        if e.kind == "hold_progress":
            if self.held is None and e.label == "Save show":
                st = self.screen.night()
                self.warm(lambda: fav.prepare(st))
            self.held = (e.label, e.progress)
            return
        self.held = None
        if e.kind == "hold_cancel":
            return
        self.waits.append([at, None])
        if e.kind == "turn":
            self.screen.turn(e.control, e.direction * e.steps)
        elif e.kind in ("hold", "repeat"):
            self.screen.hold(e.control, e.label)
        else:
            self.screen.press(e.control)

    def draw(self, now):
        dt, self.now = min(0.5, now - self.now), now
        ended = self.music.tick(dt) if self.music else False
        if self.music and (ended or self.music.state == "play"):
            self.music.view()
        self.screen.idle(now - self.last, ended)
        img = self.screen.draw(now)
        if self.held:
            st = self.screen.night()
            img = hold(img.copy(), st, self.held[0], self.held[1])
        return img

    # ---- the next scene, made while the present one is on
    def make_ahead(self, kind):
        m = self.music
        st = m.st
        i = bisect.bisect_left(
            [(d[2], d[0], d[1]) for d in sorted(self.bands[st.v.code], key=lambda d: (d[2], d[0], d[1]))],
            (st.v.date[2], st.v.date[0], st.v.date[1]),
        )
        ds = sorted(self.bands[st.v.code], key=lambda d: (d[2], d[0], d[1]))[i : i + 8] or [st.v.date]
        stops = [(d, self.bands[st.v.code][d]["venue"]) for d in ds if d in self.bands[st.v.code]] or [(st.v.date, st.v.venue)]

        def work():
            s = program.make(kind, st, stops)
            return kind, s, s.draw(6.0)

        self.ahead = self.pool.submit(work)


class Screen:
    def __init__(self, h):
        self.h, self.t0 = h, h.now

    def label(self, control):
        return None

    def night(self):
        return self.h.music.st if self.h.music else self.h.dial_night

    def turn(self, knob, steps):
        pass

    def press(self, control):
        pass

    def hold(self, control, label):
        pass

    def idle(self, still, ended):
        pass

    def date_label(self, control, code, date):
        """The holds that the Dial and Playing share."""
        s = self.h.bands[code].get(tuple(date))
        if control == "play_pause":
            return "Random show"
        if control == "select" and s and s["tapes"] > 1:
            return "Pick a tape"
        if control == "year" and s:
            return "Remove show" if self.h.is_kept(code, date) else "Save show"
        return None

    def date_hold(self, control, code, date, st):
        h = self.h
        if control == "play_pause":
            code = h.r.choice(sorted(h.bands))
            h.go(Travel(h, code, h.r.choice(sorted(h.bands[code])), "Random show"))
        elif control == "select":
            h.go(Tapes(h, code, date, st, self))
        elif control == "year":
            if h.is_kept(code, date):
                h.go(
                    Confirm(h, "Remove it?", "Deletes the copy on this box.", ("Cancel", "Remove"), lambda: h.drop(code, date), self.again)
                )
            else:
                self.save(code, date)

    def save(self, code, date):
        pass


class Dial(Screen):
    def __init__(self, h, hot=None):
        super().__init__(h)
        self.d = Dialer(h.shows, h.date())
        self.d.hot = hot
        self.last, self.today, self.saving = h.now, -9.0, None
        h.dial_night = self.d.now["st"]
        self.warm = None

    def again(self):
        h = self.h
        h.go(Dial(h, self.d.hot))

    def night(self):
        return self.d.now["st"]

    def label(self, control):
        return self.date_label(control, self.h.code, self.h.date())

    def move(self, hot):
        self.d.turn(self.h.date(), hot)
        self.h.dial_night = self.d.now["st"]
        self.saving = None

    def turn(self, knob, steps):
        was = self.h.date()
        self.h.model.turn(knob, steps)
        self.today = -9.0
        if self.h.date() != was:
            self.move(HOT[knob])
        else:
            self.d.hot = HOT[knob]

    def press(self, control):
        h = self.h
        if control == "month":
            h.go(Menu(h, self))
        elif control == "day":  # on to the next show
            h.model.next_show()
            self.move(1)
        elif control == "year":  # today in history
            t = datetime.date.today()
            on = [d for d in h.shows.dates if (d[0], d[1]) == (t.month, t.day)]
            if on:
                at = on.index(h.date()) + 1 if h.date() in on else 0
                h.set_date(on[at % len(on)])
                self.move(2)
                self.today = h.now
        elif control == "select":
            m = h.music
            if m and (m.st.v.code, m.st.v.date) == (h.code, h.date()) and m.state in ("play", "pause"):
                h.go(Playing(h))
            elif h.date() in h.shows.table:
                h.go(Travel(h, h.code, h.date(), dial=self))
            else:
                self.d.blink()
        elif control == "stop" and h.music:
            h.music.state, h.music.since = "stop", h.now
        elif control == "play_pause" and h.music:
            h.music.state = "pause" if h.music.state == "play" else "play"

    def hold(self, control, label):
        self.date_hold(control, self.h.code, self.h.date(), self.d.now["st"])

    def save(self, code, date):
        self.saving = self.h.now
        self.after = self.d.now["st"]

    def idle(self, still, ended):
        if still > IDLE and self.h.music and self.h.music.state == "play":
            v = self.h.music.st.v
            if v.code == self.h.code:
                self.h.set_date(v.date)
            self.h.go(Playing(self.h))

    def draw(self, now):
        h = self.h
        dt = max(0.0, now - self.last) * 20
        self.last = now
        kw = {}
        if now - self.today < 3:
            kw["label"] = "Today in history"
        m = h.music
        if m and m.state in ("play", "pause") and (m.st.v.code, m.st.v.date) != (h.code, h.date()):
            kw["now"] = m.st
        if self.saving is not None:
            s = now - self.saving
            if s < fav.LENGTH:
                small = "Copying it to this box."
                return fav.saving(
                    self.after,
                    s,
                    lambda date, kept, heart_r, flip: self.d.frame(
                        dt if date else 0, say_over=(fav.ADDED, small), date=date, kept=kept, heart_r=heart_r
                    ),
                )
            h.keep(h.code, h.date())
            self.saving = None
            self.d.now["st"].v = replace(self.d.now["st"].v, kept=True)
        return self.d.frame(dt, **kw)


class Travel(Screen):
    def __init__(self, h, code, date, label=None, dial=None):
        super().__init__(h)
        self.code, self.date_, self.label_ = code, tuple(date), label
        st = h.night(code, date)
        self.st = st
        show = h.shows if code == h.code else Shows(code, mybox.name_of(code), h.bands[code], h.kept)
        days, counts = (show.days(date[0], date[2]), dict(show.counts)) if dial else ((), None)
        self.songs = h.songs(code, date)
        st.v = replace(st.v, track=self.songs[0], n=1, N=len(self.songs), frac=0.0)
        self.trip = Trip(st, datetime.date.today().year, days, counts, label=label)
        self.stage = None
        self.wait = h.r.uniform(1.3, 2.8)  # a tape takes this long to load, or longer; the flight lasts until it is there
        self.land = None

    def night(self):
        return self.st

    def press(self, control):
        if control == "stop":
            self.h.go(Dial(self.h))

    def turn(self, knob, steps):
        h = self.h
        h.go(Dial(h, HOT[knob]))
        h.screen.turn(knob, steps)

    def draw(self, now):
        h, i = self.h, (now - self.t0) * 20
        if self.stage is None and i > 9:
            self.stage = h.pool.submit(self.trip.prepare)  # the stage it lands on is set up during the flight
        if self.land is None and now - self.t0 >= self.wait and self.stage and self.stage.done():
            self.land = max(24.0, i)
        if self.land is not None and i >= Trip.length(self.land):
            if self.code != h.code:
                h.band(self.code, self.date_)
            h.set_date(self.date_)
            h.music = Music(self.st, self.songs)
            h.go(Playing(h, spin=i / 20))
            return h.screen.draw(now)
        return self.trip.frame(i, self.land)


class Playing(Screen):
    def __init__(self, h, notice=None, spin=0.0):
        super().__init__(h)
        self.st = h.music.st
        self.spin0 = h.now - spin
        self.notice, self.lamp, self.still = notice, None, None
        self.saving = None
        self.seen = h.music.n
        h.ahead, self.asked = None, False

    def ask(self):
        """The scene for this song, made in good time, but not while the first pictures of this screen are due."""
        h, self.asked = self.h, True
        m, v = h.music, self.st.v
        self.kind = program.scene_for(program.order(v.code, self.st.seed), m.n + 1, len(m.songs), m.title, 0.0, v.code)
        shows = h.shows if v.code == h.code else Shows(v.code, mybox.name_of(v.code), h.bands[v.code], h.kept)
        h.warm(lambda: Dialer(shows, v.date).frame())  # a turn of a knob goes to the Dial: its hills and bulbs in this show's colors
        h.make_ahead(self.kind)

    def again(self):
        self.h.go(Playing(self.h))

    def label(self, control):
        v = self.st.v
        if control == "ffwd":
            return "Skip ahead"
        if control == "rewind":
            return "Skip back"
        return self.date_label(control, v.code, v.date)

    def turn(self, knob, steps):
        """A date knob goes to the Dial, at the show that plays."""
        h, v = self.h, self.st.v
        if v.code != h.code:
            h.band(v.code, v.date)
        h.set_date(v.date)
        h.go(Dial(h, HOT[knob]))
        h.screen.turn(knob, steps)

    def press(self, control):
        h, m = self.h, self.h.music
        if control == "month":
            h.go(Menu(h, self))
        elif control == "play_pause":
            if m.state in ("stop", "end"):
                m.n, m.at = 0, 0.0
            m.state, m.since = ("pause" if m.state == "play" else "play"), h.now
        elif control == "stop":
            m.state, m.since, m.at = "stop", h.now, 0.0
        elif control in ("ffwd", "rewind") and m.state != "end":
            m.skip(1 if control == "ffwd" else -1)
            m.view()
        self.still = None

    def hold(self, control, label):
        m, v = self.h.music, self.st.v
        if control in ("ffwd", "rewind"):  # in this test a song is 40 seconds long, so a seek is short as well
            m.at = max(0.0, min(SONG - 1, m.at + (6 if control == "ffwd" else -3)))
            self.notice = ("+30 sec" if control == "ffwd" else "-15 sec", self.h.now)
            m.view()
        else:
            self.date_hold(control, v.code, v.date, self.st)

    def save(self, code, date):
        self.saving = self.h.now

    def idle(self, still, ended):
        h = self.h
        if ended:
            self.still = None
        if not self.asked and h.art_on and h.music.state == "play" and h.now - self.t0 > 1.2:
            self.ask()
        if h.art_on and h.music.state == "play" and still > h.art_after and self.saving is None and h.ahead and h.ahead.done():
            h.go(Art(h, self))

    def words(self, now):
        """(notice for the sign, words in place of the song) for the state the music is in."""
        s = self.h.music.state
        if self.notice and now - self.notice[1] < 1.2:
            return self.notice[0], None
        return {"pause": ("Paused", None), "stop": ("Stopped", "PLAY starts over"), "end": ("The end", "PLAY to hear it again")}.get(
            s, (None, None)
        )

    def draw(self, now):
        h, m, st = self.h, self.h.music, self.st
        t = now - self.spin0
        if self.saving is not None:
            s = now - self.saving
            if s < fav.LENGTH:
                return fav.saving_playing(st, s, t)
            h.keep(st.v.code, st.v.date)
            st.v = replace(st.v, kept=True)
            self.saving = None
        notice, foot = self.words(now)
        want = {"play": 1.0, "pause": 0.38}.get(m.state, 0.0)
        gone = now - m.since if m.since > self.t0 - 0.5 or self.lamp is not None else 9.0
        was = self.lamp if self.lamp is not None else want
        lamp = motion.lamp(was, want, gone)
        if m.state == "play":
            if want != was:
                if gone >= motion.LAMP:
                    self.lamp = want
                return playing(st, t, lamp=lamp)
            self.lamp = want
            turn, flip = motion.sign(now - self.t0, len(st.turns))
            page = motion.page(now - self.t0)
            if notice:
                return playing(st, t, turn=turn, notice=notice, flip=motion.notice(now - self.notice[1]), page=page)
            return playing(st, t, turn=turn, flip=flip, page=page)
        if self.still is not None and self.still[0] == (m.state, notice, m.n):  # a paused show stands still
            return self.still[1]
        n, frac = {"stop": (1, 0.0), "end": (len(m.songs), 1.0)}.get(m.state, (None, None))
        img = playing(
            st,
            self.stop_at(t),
            notice=notice,
            foot=foot,
            lamp=lamp,
            frac=frac,
            n=n,
            flip=motion.notice(now - m.since),
            page=motion.page(m.since - self.t0),
        )
        if gone >= motion.LAMP:
            self.lamp, self.still = want, ((m.state, notice, m.n), img)
        return img

    def stop_at(self, t):
        if self.h.music.state != "play" and not hasattr(self, "frozen"):
            self.frozen = t
        return getattr(self, "frozen", t)


class Art(Screen):
    """Full-screen art. The moon on Playing opens, and closes again when a control is touched."""

    def __init__(self, h, play):
        super().__init__(h)
        self.play, self.st = play, h.music.st
        self.kind, self.art, self.first = h.ahead.result()
        h.ahead = None
        self.old = play.draw(h.now)
        self.at, self.clock, self.named = (MX, MY, MR), h.now, -99.0  # where the record opens, when, and since when the song's name is up
        self.next_, self.closing = None, None
        self.shown = self.first
        self.planned, self.waiting = False, False

    def plan(self):
        """What comes after this song. Asked for once the record has opened, so that nothing competes with it."""
        h, m = self.h, self.h.music
        self.planned = True
        n, code = min(m.n + 1, len(m.songs) - 1), self.st.v.code
        kind = program.scene_for(program.order(code, self.st.seed), n + 1, len(m.songs), m.songs[n], 0.0, code, shown=self.kind)
        h.make_ahead(kind or self.kind)

    def leave(self):
        self.closing = (self.h.now, self.shown)
        self.back = playing(self.st, 0.0)

    def turn(self, knob, steps):
        self.play.turn(knob, steps)

    def press(self, control):
        h = self.h
        if control == "month":
            h.go(Menu(h, self.play))
        else:
            if control in ("play_pause", "stop", "ffwd", "rewind"):
                self.play.press(control)
            self.leave()

    def idle(self, still, ended):
        h = self.h
        if self.closing:
            return
        if h.music.state != "play":
            self.leave()
        elif ended:
            self.named = h.now
            self.waiting = True
        if not self.planned and h.now - self.clock > 1.8:
            self.plan()
        if self.waiting and self.planned and h.ahead and h.ahead.done():
            self.old = self.shown
            self.kind, self.art, self.first = h.ahead.result()
            h.ahead = None
            self.at, self.clock, self.waiting, self.planned = (W / 2, H / 2, 8.0), h.now, False, False

    def draw(self, now):
        h = self.h
        if self.closing:
            p, turn = motion.closing(now - self.closing[0])
            if p <= 0:
                keep = self.play
                h.go(Playing(h, spin=0.0))
                h.screen.lamp = keep.lamp if h.music.state == "play" else 1.0
                return h.screen.draw(now)
            return through(self.st, self.back, self.closing[1], p, MX, MY, MR, rot=turn)
        p, turn = motion.opening(now - self.clock)
        if p < 1:
            img = through(self.st, self.old, self.first, p, *self.at, rot=turn)
        else:
            img = self.art.draw(6.0 + now - self.clock - motion.OPEN)
            self.shown = img
        up = motion.named(now - self.named)
        if up > 0:
            img = caption(img.copy() if p >= 1 else img, self.st, up)
        return img


class List(Screen):
    """Any list. The small moon rolls after the knob."""

    def __init__(self, h, origin, sel=0):
        super().__init__(h)
        self.origin, self.sel, self.at, self.last = origin, sel, float(sel), h.now
        self.st = origin.night() if origin else h.dial_night
        self.items, self.looks, self.full, self.head = [], None, None, None
        self.fill()

    def night(self):
        return self.st

    def fill(self):
        pass

    def turn(self, knob, steps):
        i, step = self.sel, 1 if steps > 0 else -1
        for _ in range(abs(steps)):
            j = i + step
            while 0 <= j < len(self.items) and "dim" in self.items[j][2]:
                j += step
            if not 0 <= j < len(self.items):
                break
            i = j
        self.sel = i

    def press(self, control):
        if control in ("select", "day", "year"):
            self.choose(self.sel, self.items[self.sel][0])
        elif control == "month":
            self.up()
        elif control == "stop":
            self.h.back_to(self.origin)

    def up(self):
        self.h.back_to(self.origin)

    def choose(self, i, name):
        self.up()

    def idle(self, still, ended):
        if still > IDLE:
            self.h.back_to(self.origin)

    def draw(self, now):
        dt, self.last = now - self.last, now
        self.at = motion.roll(self.at, self.sel, dt)
        self.fill()
        kw = dict(head=self.head, top_room=46) if self.head else {}
        return rows(self.st, self.items, self.at, self.looks, full=self.full, **kw)


class Menu(List):
    warmed = False

    def draw(self, now):
        h, origin = self.h, self.origin
        if not self.warmed and h.screen is self and now - self.t0 > 0.3:  # what one click further on would show
            self.warmed = True
            for screen in (ThisDay, Favorites, Settings):
                h.warm(lambda screen=screen: screen(h, origin).draw(h.now))
        return super().draw(now)

    def fill(self):
        h = self.h
        d, t = h.date(), datetime.date.today()
        here = self.origin.date_of() if isinstance(self.origin, Dial) else h.music.st.v.date if h.music else d
        code = h.code if isinstance(self.origin, Dial) or not h.music else h.music.st.v.code
        self.show = (code, tuple(here))
        tapes = h.bands[code].get(tuple(here), {"tapes": 0})["tapes"]
        n = sum(1 for b in h.bands.values() for x in b if x[:2] == (t.month, t.day))
        k = len(h.kept)
        self.items = [
            ("Random show", "Surprise me", ""),
            ("This day", f"{MON[t.month - 1].title()} {t.day}: {n} show{'s' * (n != 1)}", "" if n else "dim"),
            ("Favorites", "Hold YEAR to save a show" if not k else "1 show" if k == 1 else f"{k} shows", ""),
            ("Artist", mybox.name_of(h.code), ""),
            ("Tapes", f"{tapes} for {MON[here[0] - 1].title()} {here[1]} {here[2]}", "" if tapes > 1 else "dim"),
            ("Speaker", h.room, ""),
            ("Volume", f"Headphone jack: {h.vol}", ""),
            ("Tour mode", "On: play the next show" if h.tour else "Off: stop at the end", ""),
            ("Settings", "Wi-Fi, update, power", ""),
            ("Back", "Back to the music" if h.music else "", ""),
        ]

    def choose(self, i, name):
        h = self.h
        if name == "Random show":
            code = h.r.choice(sorted(h.bands))
            h.go(Travel(h, code, h.r.choice(sorted(h.bands[code])), "Random show"))
        elif name == "This day":
            h.go(ThisDay(h, self.origin))
        elif name == "Favorites":
            h.go(Favorites(h, self.origin))
        elif name == "Artist":
            h.go(Artists(h, self.origin))
        elif name == "Tapes":
            h.go(Tapes(h, *self.show, self.st, self.origin))
        elif name == "Speaker":
            h.go(Speaker(h, self.origin))
        elif name == "Volume":
            h.go(Volume(h, self.origin))
        elif name == "Tour mode":
            h.tour = not h.tour
        elif name == "Settings":
            h.go(Settings(h, self.origin))
        else:
            h.back_to(self.origin)


class Sub(List):
    """A list one level down: MONTH goes back to the menu it came from."""

    parent, row = Menu, 0

    def up(self):
        self.h.go(self.parent(self.h, self.origin, self.row))


class Settings(Sub):
    row = 8

    def fill(self):
        self.items = [
            ("Visuals", "Full-screen art: " + ("on" if self.h.art_on else "off"), ""),
            ("Wi-Fi", "Set up a network", ""),
            ("Info", "Address and version", ""),
            ("Update", "Get the latest version", ""),
            ("Restart", "Back in about a minute", ""),
            ("Shut down", "Turn off safely", ""),
            ("Back", "", ""),
        ]

    def choose(self, i, name):
        h = self.h
        if name == "Visuals":
            h.art_on = not h.art_on
        elif name == "Info":
            h.go(
                Page(
                    h,
                    lambda t: info(
                        self.st,
                        (
                            ("Wi-Fi", "Not read in this test"),
                            ("Address", "Not read in this test"),
                            ("Version", "Paper Moon, hands-on test"),
                            ("Hardware", "Raspberry Pi 4"),
                        ),
                    ),
                    None,
                    self.again,
                )
            )
        elif name in ("Restart", "Shut down"):
            word = ("Back in about a minute.", "The music will stop.")[name == "Shut down"]
            h.go(Confirm(h, name + "?", word, ("Cancel", name), None, self.again, "Not in this test"))
        elif name in ("Wi-Fi", "Update"):
            h.go(Page(h, lambda t: message(self.st, "Not in this test", "", ((None, name + " is in the app"),), "up", t), 2.0, self.again))
        else:
            self.up()

    def again(self):
        self.h.go(Settings(self.h, self.origin, self.sel))


class ThisDay(Sub):
    row = 1

    def fill(self):
        if self.items:
            return
        h, t = self.h, datetime.date.today()
        self.found = sorted(((d, c) for c, b in h.bands.items() for d in b if d[:2] == (t.month, t.day)), key=lambda x: (x[0][2], x[1]))[
            :60
        ]
        self.items = [
            (mybox.name_of(c), f"{d[2]}  {h.bands[c][d]['venue'] or 'The tape does not say where'}", "") for d, c in self.found
        ] + [("Back", "", "")]
        self.looks = Looks([lambda c=c, d=d: self.look(c, d) for d, c in self.found] + [self.st])

    def look(self, c, d):
        made = self.__dict__.setdefault("made", {})
        if c not in made:
            made[c] = self.h.night(c, d)
        return made[c]

    def choose(self, i, name):
        if i >= len(self.found):
            return self.up()
        d, c = self.found[i]
        self.h.go(Travel(self.h, c, d))


class Favorites(Sub):
    row = 2

    def __init__(self, h, origin, sel=0):
        self.nights = {}
        super().__init__(h, origin, sel)

    def fill(self):
        h = self.h
        m = h.music
        here = (h.code, h.date()) if isinstance(self.origin, Dial) or not m else (m.st.v.code, m.st.v.date)
        self.here = here if here[1] in h.bands[here[0]] else None
        for key in h.kept + ([self.here] if self.here else []):
            if key not in self.nights:
                self.nights[key] = h.night(*key)
        kept = [(self.nights[k], h.copy_state(k)) for k in h.kept]
        on = self.nights.get((m.st.v.code, m.st.v.date)) if m and m.state in ("play", "pause") else None
        self.items, looks, self.full = fav.items(kept, (self.nights[self.here], self.here in h.kept) if self.here else None, on)
        self.looks = [x or self.st for x in looks]
        self.sel = min(self.sel, len(self.items) - 1)

    def choose(self, i, name):
        h = self.h
        if name == "Random favorite":
            return h.go(Travel(h, *h.r.choice(h.kept), "Random favorite"))
        if name == "Save this show":
            h.keep(*self.here)
            return self.fill()
        if name == "Remove this show":
            return h.go(
                Confirm(
                    h,
                    "Remove it?",
                    "Deletes the copy on this box.",
                    ("Cancel", "Remove"),
                    lambda: h.drop(*self.here),
                    lambda: h.go(Favorites(h, self.origin)),
                )
            )
        k = i - (len(self.items) - 1 - len(h.kept))
        if 0 <= k < len(h.kept):
            return h.go(Travel(h, *h.kept[k]))
        self.up()


class Artists(Sub):
    row = 3

    def __init__(self, h, origin, sel=None):
        self.codes = sorted(h.bands, key=lambda c: mybox.name_of(c).casefold())
        super().__init__(h, origin, self.codes.index(h.code) if sel is None else sel)

    def fill(self):
        if self.items:
            return
        h = self.h
        self.items = [(mybox.name_of(c), "", "on" if c == h.code else "") for c in self.codes] + [("Back", "", "")]
        years = lambda c: (min(d[2] for d in h.bands[c]), max(d[2] for d in h.bands[c]))
        self.looks = Looks([lambda c=c: Night(face(mybox.name_of(c), c, years(c))) for c in self.codes] + [self.st])

    def choose(self, i, name):
        h = self.h
        if i >= len(self.codes):
            return self.up()
        code = self.codes[i]
        if code == h.code:
            return h.back_to(self.origin)
        st = self.looks[i]

        def then():
            h.music = None
            h.band(code)
            h.go(Dial(h))

        h.go(
            Page(h, lambda t: message(st, name, "", ((None, "Getting their shows"), (None, "Back in a few seconds")), "work", t), 1.6, then)
        )


class Tapes(List):
    def __init__(self, h, code, date, st, origin):
        self.code, self.date_ = code, tuple(date)
        super().__init__(h, origin)
        self.st = st

    def fill(self):
        if self.items:
            return
        s = self.h.bands[self.code][self.date_]
        kinds = [mybox.kind_of(dict(ids=[i], source=s["source"]), self.h.repo) for i in s["ids"]]
        names = [KIND_NAMES.get(k, "Recording") for k in kinds]
        many = collections.Counter(names)
        seen = collections.Counter()
        for k, (n, ident) in enumerate(zip(names, s["ids"])):
            seen[n] += 1
            self.items.append((f"{n} {seen[n]}" if many[n] > 1 else n, ".".join(ident.split(".")[1:]) or ident, "on" if k == 0 else ""))
        self.items.append(("Back", "", ""))

    def choose(self, i, name):
        if name == "Back":
            return self.h.back_to(self.origin)
        self.h.go(Travel(self.h, self.code, self.date_))


class Speaker(Sub):
    row = 5

    def fill(self):
        h = self.h
        self.items = [
            (n, "Headphone jack" if n == "This box" else "", "on" if n == h.room else "")
            for n in ("This box", "Living Room", "Living Room + Kitchen")
        ] + [("Search again", "", ""), ("Back", "", "")]

    def choose(self, i, name):
        h = self.h
        if name in ("Back", "Search again"):
            return self.up()
        if name == h.room:
            return h.back_to(self.origin)
        h.room = name
        h.go(
            Page(
                h,
                lambda t: message(self.st, "Speaker changed", "", ((None, name), (None, "The music plays there now")), "up", t),
                2.0,
                lambda: h.back_to(self.origin),
            )
        )


class Volume(Screen):
    def __init__(self, h, origin):
        super().__init__(h)
        self.origin, self.st = origin, origin.night()

    def night(self):
        return self.st

    def turn(self, knob, steps):
        self.h.vol = max(0, min(100, self.h.vol + 5 * steps))

    def press(self, control):
        if control == "stop":
            self.h.back_to(self.origin)
        elif control in ("select", "month", "day", "year"):
            self.h.go(Menu(self.h, self.origin, 6))

    def idle(self, still, ended):
        if still > IDLE:
            self.h.go(Menu(self.h, self.origin, 6))

    def draw(self, now):
        return volume(self.st, self.h.vol)


class Confirm(List):
    def __init__(self, h, title, small, choices, act, after, refuse=None):
        self.words, self.choices, self.act, self.after, self.refuse = (title, small), choices, act, after, refuse
        super().__init__(h, h.screen)

    def fill(self):
        self.head = self.words
        self.items = [(c, "", "") for c in self.choices]

    def up(self):
        self.after()

    def choose(self, i, name):
        h = self.h
        if i == 0:
            return self.after()
        if self.act:
            self.act()
            return self.after()
        h.go(Page(h, lambda t: message(self.st, self.refuse, "", ((None, name + " is in the app"),), "up", t), 2.0, self.after))


class Page(Screen):
    """A screen that goes on by itself after some seconds, or at any control."""

    def __init__(self, h, paint, seconds, then):
        super().__init__(h)
        self.paint, self.seconds, self.then = paint, seconds, then
        self.st = h.screen.night()

    def night(self):
        return self.st

    def turn(self, knob, steps):
        self.then()

    def press(self, control):
        self.then()

    def idle(self, still, ended):
        if self.seconds and self.h.now - self.t0 > self.seconds:
            self.then()

    def draw(self, now):
        return self.paint(now - self.t0)


def _back_to(self, origin):
    """Closing a list: the screen it was opened from, as it is now."""
    if isinstance(origin, Dial):
        self.go(Dial(self, origin.d.hot))
    elif self.music:
        self.go(Playing(self))
    else:
        self.go(Dial(self))


Hands.back_to = _back_to
Dial.date_of = lambda self: self.h.date()


# ------------------------------------------------------------------ the knobs, or the keyboard
KEYS = {
    "m": ("turn", "month", -1),
    "M": ("turn", "month", 1),
    "d": ("turn", "day", -1),
    "D": ("turn", "day", 1),
    "y": ("turn", "year", -1),
    "Y": ("turn", "year", 1),
    "\x1b[D": ("turn", "day", -1),
    "\x1b[C": ("turn", "day", 1),
    "\x1b[A": ("turn", "year", 1),
    "\x1b[B": ("turn", "year", -1),
    " ": ("tap", "select", 0),
    "\n": ("tap", "select", 0),
    "1": ("tap", "month", 0),
    "2": ("tap", "day", 0),
    "3": ("tap", "year", 0),
    "p": ("tap", "play_pause", 0),
    "x": ("tap", "stop", 0),
    "f": ("tap", "ffwd", 0),
    "r": ("tap", "rewind", 0),
    "k": ("hold", "year", 0),
    "t": ("hold", "select", 0),
    "z": ("hold", "play_pause", 0),
}


class Keys:
    """Keys from the terminal as they are, arrows included. Quietly does nothing when there is no terminal."""

    def __enter__(self):
        self.old = None
        try:
            import termios
            import tty

            self.old = termios.tcgetattr(sys.stdin)
            tty.setcbreak(sys.stdin.fileno())
        except Exception:
            pass
        return self

    def __exit__(self, *_):
        if self.old is not None:
            import termios

            termios.tcsetattr(sys.stdin, termios.TCSADRAIN, self.old)

    @property
    def live(self):
        return self.old is not None

    def raw(self):
        if self.live and select.select([sys.stdin], [], [], 0)[0]:
            k = os.read(sys.stdin.fileno(), 3).decode("ascii", "ignore")
            return k if k in KEYS else k[:1]
        return ""


def from_key(k, hands):
    kind, control, way = KEYS[k]
    label = hands.label(control)
    if kind == "hold" and label is None:
        return []
    out = []
    if kind == "hold":
        out = [
            SimpleNamespace(kind="hold_progress", control=control, label=label, progress=p / 6, direction=0, steps=0) for p in range(1, 7)
        ]
    return out + [SimpleNamespace(kind=kind, control=control, label=label, progress=None, direction=way, steps=abs(way))]


def real_knobs(hands):
    """The box's own knobs and buttons, through the app's input code. None, and why, when they can't be had."""
    try:
        from timemachine import controls
        from timemachine.ui.input import GpioInput

        board = controls.Time_Machine_Board(mdy_bounds=None, with_screen=False)
        board.setup_knobs([(1, 12), (1, 31), (0, 70)])
        return GpioInput(board, hands.label, hands.token), ""
    except Exception as e:
        return None, f"{type(e).__name__}: {e}"


def smooth():
    """Two settings of Python that keep the drawing even while the next scene is being made on another thread: hand over after half a
    millisecond instead of five, and don't look through everything that was loaded at the start each time memory is tidied."""
    sys.setswitchinterval(0.0005)
    gc.collect()
    gc.freeze()


def run(display, args):
    """The test itself. Returns the lines to paste back."""
    with Keys() as keyboard:
        return _run(display, args, keyboard)


def _run(display, args, keyboard):
    print("Reading the shows on this box. This can take half a minute.")
    h = Hands(args.repo)
    smooth()
    print(f"{sum(len(b) for b in h.bands.values()):,} shows of {len(h.bands)} bands.")
    knobs, why = (None, "not asked for") if args.no_knobs else real_knobs(h)
    print(
        "The knobs and buttons on the box are live. Nothing makes a sound and nothing is saved.\n"
        if knobs
        else f"I can't read the knobs ({why}). Use the keyboard.\n"
    )
    print("A song lasts 40 seconds here. Leave Playing alone for 12 seconds and the art opens.")
    print(
        "Keyboard, if you want it: left and right turn DAY, up and down turn YEAR, m and M turn MONTH, space is SELECT,\n"
        "  1 menu   2 next show   3 today in history   p play or pause   x stop   f r skip   k hold YEAR   t hold SELECT   z hold PLAY   q quit\n"
    )
    begin, last, ms, sent, slow, broke = time.monotonic(), -1, [], 0, collections.Counter(), []
    later = collections.deque()

    def shown(waits, at):  # called by the sending thread, once a picture is on the panel
        for w in waits:
            w[1] = at - begin - w[0]

    sender = panel.Sender(display, shown)
    display.fade(1.0, 0.3)
    try:
        while True:
            now = time.monotonic() - begin
            while knobs:
                try:
                    e = knobs.events.get_nowait()
                except queue.Empty:
                    break
                h.event(e, e.t - begin if hasattr(e, "t") else now)
            k = keyboard.raw()
            if k == "q":
                break
            if k in KEYS:
                later.extend((now + i * 0.07, e) for i, e in enumerate(from_key(k, h)))
            while later and later[0][0] <= now:
                h.event(later.popleft()[1], now)
            f = int(now * FPS)
            if f == last:
                time.sleep(0.0015)
                continue
            last = f
            a = time.perf_counter()
            name = type(h.screen).__name__
            try:
                img = h.draw(now)
            except Exception as error:
                line = f"{name}: {type(error).__name__}: {error}"
                if line not in broke:
                    broke.append(line)
                    print("      that screen broke, going back to the Dial. " + line)
                if len(broke) > 12:
                    raise
                h.go(Dial(h))
                continue
            data = to565(img).astype(">u2")
            took = (time.perf_counter() - a) * 1000
            ms.append(took)
            slow[name] = max(slow[name], took)
            fresh = [w for w in h.waits if w[1] is None]
            for w in fresh:
                w[1] = -1.0
            sender.send(data, fresh)
            sent += 1
            if not keyboard.live and not knobs and now > args.seconds:
                break
    except KeyboardInterrupt:
        pass
    finally:
        if knobs:
            knobs.close()
        sender.close()
        h.pool.shutdown(wait=False)
        h.side.shutdown(wait=False)
    gone = max(0.1, time.monotonic() - begin)
    ms.sort()
    waits = sorted(w[1] * 1000 for w in h.waits if w[1] and w[1] > 0)
    out = [
        panel.about(),
        (
            f"hands-on, {gone:.0f} s, {sent / gone:.1f} pictures a second, drawing {ms[len(ms) // 2]:.1f} ms, slowest in 20 {ms[int(len(ms) * .95)]:.1f}, worst {ms[-1]:.1f}"
            if ms
            else "hands-on: nothing drawn"
        ),
    ]
    if waits:
        out.append(
            f"from a control to the screen: {len(waits)} times, middle {waits[len(waits) // 2]:.0f} ms, slowest in 20 {waits[int(len(waits) * .95)]:.0f}, worst {waits[-1]:.0f}"
        )
    out.append("slowest picture on each screen: " + ", ".join(f"{n} {v:.0f}" for n, v in slow.most_common()))
    if not knobs:
        out.append("knobs: " + why)
    return out + ["broke: " + b for b in broke]


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--no-knobs", action="store_true", help="only the keyboard")
    p.add_argument("--seconds", type=float, default=20, help="how long to run when there is neither a keyboard nor knobs")
    panel.main(p, run)
