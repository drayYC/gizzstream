"""What the paper look lays over a screen: its lists, questions, messages, Volume, Info, the Wi-Fi code and
Collecting shows, drawn by `papermoon` from the data of a request.

A cover is a part that takes the place of a screen for a while. The scene keeps that screen and puts it back, so a
cover draws from its own message and touches nothing of what is under it. All of it runs on `ui-renderer`.

When the paper picture of a list fails, the picture that the request draws itself takes its place, so that the box
can still be used from its menu.
"""
import functools
import math

import numpy as np

from .anim import COLLECT_STEP, Said, ShutDown
from .menus import UNSAID, band_look
from .papermoon import adapter, letters, lists, messages, motion, places

NOWHERE = "On the road"  # a saved show whose venue says nothing; `UNSAID` is the same for a show of the day
SPEAKER = "Speaker"  # a room whose name the fonts have no letter of
ROOM, BULB = 118, 9  # the pixels for a row's name, and what the lit bulb of the row in use takes of them
FOOT, STARS = 126, (8.0, 54.0)  # where a second line ends, and where it starts without and with stars
UNRATED = "Not rated  "  # how the second line of a tape without a rating begins; its identifier follows
NETWORK = "Your network"  # a network whose name the fonts have no letter of
INFO_LABELS = ("Wi-Fi", "Address", "Version", "Hardware")  # in the order of the values a request says
# The seconds after which a moon lies still. A moon that set would go on turning behind the hill, unseen; one that is
# up or at work never rests
REST = {"fallen": 6.25, "set": 2.0}


def said(request):
    """What the message of `request` says. Shut down's carries no data: its class says it."""
    return Said("see-you") if isinstance(request, ShutDown) else request.data


def _lines(*words):
    """Foot lines that name no button."""
    return tuple((None, line) for line in words)


# What each message says: (title, small line, foot lines, what the moon does, whether it wears the box's own night).
# `{0}` stands for the name the message needs; a foot line is (button or None, words).
SAYS = {
    "starting": ("Time Machine", "", _lines("Connecting to Wi-Fi", "This can take a minute"), "work", True),
    "looking": ("Time Machine", "", _lines("Still looking for Wi-Fi", "Check that the router is on"), "work", True),
    "loading": ("Time Machine", "", _lines("Loading shows", "Almost there"), "work", True),
    "switching": ("{0}", "", _lines("Getting their shows", "Back in a few seconds"), "work", False),
    "didnt-load": ("This show didn't load", "{0}", (("SELECT", "tries again"), ("STOP", "goes back")), "fallen", False),
    "no-speaker": ("Can't find the speaker", "", _lines("{0}", "Playing on this box instead"), "fallen", False),
    "no-wifi": ("Lost the Wi-Fi", "Trying again. The music comes back on its own.", (), "fallen", False),
    "rolled-back": ("The update was undone", "", _lines("The version from before is back."), "fallen", False),
    "speaker-changed": ("Speaker changed", "", _lines("{0}", "The music plays there now"), "up", False),
    "speaker-kept": ("Couldn't switch", "", _lines("Still playing on", "{0}"), "fallen", False),
    "update": ("Update", "", _lines("{0}", "One moment"), "work", False),
    "update-ok": ("{0}", "", _lines("Press any button"), "up", False),
    "update-failed": ("{0}", "", _lines("Press any button"), "fallen", False),
    "see-you": ("See you soon", "", _lines("Shutting down", "Unplug when it goes dark"), "set", False),
    "right-back": ("Be right back", "", _lines("Restarting", "Back in about a minute"), "set", False),
    "refused-shutdown": ("Couldn't shut down", "", _lines("Run install_service.sh once"), "fallen", False),
    "refused-restart": ("Couldn't restart", "", _lines("Run install_service.sh once"), "fallen", False),
    "setup-starting": ("Wi-Fi setup", "", _lines("Starting", "One moment"), "work", True),
    "setup-by-hand": ("Join this Wi-Fi", "",
                      ((None, "On your phone, join"), ("{0}", ""), (None, "Then a page opens by itself")), "up", True),
    "setup-phone": ("Pick your Wi-Fi", "on the phone", (), "up", True),
    "setup-joining": ("Joining your Wi-Fi", "", _lines("{0}", "About 30 seconds"), "work", True),
    "setup-joined": ("Joined your Wi-Fi", "", _lines("{0}"), "up", True),
    "setup-failed": ("Couldn't join the Wi-Fi", "", _lines("{0}", "Check the password on your phone"), "fallen", True),
    "setup-trying": ("Trying saved Wi-Fi", "", _lines("About 30 seconds"), "work", True),
    "setup-leaving": ("Reconnecting", "", _lines("About 30 seconds"), "work", True),
    "setup-refused": ("Couldn't start Wi-Fi setup", "{0}", (), "fallen", True),
    "fav-added": ("Favorite added", "{0}", (), "up", False),
    "fav-failed": ("Couldn't add it", "", (), "fallen", False),
}


class Part:
    """What is on screen: a subclass for each kind of screen.

    `picture(now)` returns the float RGB picture at `now` and leaves the three facts below as they are in it.
    """

    kind = ""  # the screen it is, for what a later message makes of it
    covers = False  # it is laid over a screen, which is kept and comes back
    night = None  # the Night on show
    moving = False  # a move is under way, which `after` waits for
    still = False  # the picture will not change any more
    watch = None  # what the renderer's slow guard counts the pictures of
    image = None  # set: it goes to the panel as today's pictures do, in place of the packed one of the paper look

    def picture(self, now):
        raise NotImplementedError

    def current(self, now):
        """The part that draws at `now`: one that has run out puts the next one on."""
        return self

    def leave(self):
        """A saving notice is coming, and it goes over Playing or the Dial only: a part that is neither puts
        Playing on at once."""

    def back(self, message):
        """The cover over this part has gone and `message` is what comes next: the part that takes it, or None when
        this one is of no use to it. No knob opens a Dial from under a cover, so only a Dial goes on to one."""
        return None if message.kind == "dial" else self

    def cancel(self):
        """The part goes: cancel the jobs it asked for."""


def fitted(text, whole):
    """`text` when `whole(text)`, else without as many of its last words as it takes, and a mark of the cut. One word
    that is too wide by itself is left to `papermoon`, which cuts it by the letter."""
    # cut what will be drawn: words the fonts leave out would take the room of the ones they write
    text = letters.plain(text)
    if whole(text):
        return text
    words = text.split()
    while len(words) > 1:
        words.pop()
        cut = " ".join(words) + "…"
        if whole(cut):
            return cut
    return text


def _fitted_tape(text, whole):
    """`fitted` for a tape without a rating. The identifier is one word, and without it every tape of a date would
    read the same: the parts between its dots go one at a time. A first part that is too wide is left to
    `papermoon`."""
    if whole(text):
        return text
    parts = text[len(UNRATED):].split(".")
    while len(parts) > 1:
        parts.pop()
        cut = UNRATED + ".".join(parts) + "…"
        if whole(cut):
            return cut
    return text


def readable(text):
    """Whether the fonts have a letter of `text`."""
    return bool(letters.plain(text).strip())


@functools.lru_cache(maxsize=256)
def _place(venue):
    """The hall and the town of a raw venue line, as the list writes them, or "" when it says neither."""
    p = places.read(venue)
    return ", ".join(q for q in (p["hall"], places.place_name(p)) if q and readable(q))


def _venue_line(value, place):
    """The second line of a row with a venue. `papermoon` gives up the last parts of it at the commas and keeps the
    town; a hall that would still be too long is cut here at a word, as `papermoon` would cut it by the letter."""
    text = f"{value}  {place}"
    if not lists.fit_value(text, FOOT - STARS[0])[0].endswith("…"):
        return text
    hall, comma, rest = place.partition(", ")
    hall = fitted(hall, lambda t: letters.TEXT.width(f"{value}  {t}", 7) <= FOOT - STARS[0])
    return f"{value}  {hall}{comma}{rest}"


def _title(text):
    return fitted(text, lambda t: letters.flow_lines(t, letters.CUT, 15, 146, 1)[1])


def _note(text):
    return fitted(text, lambda t: letters.TEXT.width(t, 7) <= 146)


def _item(level, row):
    """`row` as `lists.rows` takes it: (name, second line, flags)."""
    name, value = row.name, row.value
    if not readable(name):
        name = SPEAKER if row.key[0] == "room" else row.look[0] if row.look else name
    place = "" if row.venue is None else _place(row.venue)
    if place:
        value = _venue_line(value, place)
    else:
        if row.venue is not None:  # a venue line that says nothing: our own words, which are cut as ours are
            value = f"{value}  {UNSAID if level == 'thisday' else NOWHERE}"
        stars, text = value if isinstance(value, tuple) else (None, value)
        if row.look and not readable(row.look[1]) and row.look[1] and text.endswith("  " + row.look[1]):
            # only the name at the end: a blank one is also the space between the parts of a line
            text = text[:len(text) - len(row.look[1])] + row.look[0]
        elif row.code and not readable(text):
            text = row.code
        elif row.key == ("speaker",) and not readable(text):
            text = SPEAKER
        room = FOOT - STARS[stars is not None]
        cut = _fitted_tape if level == "tapes" and text.startswith(UNRATED) else fitted
        text = cut(text, lambda t: letters.TEXT.width(t, 7) <= room)
        value = text if stars is None else (stars, text)
    room, has = ROOM - (BULB if "on" in row.flags else 0), bool(value)
    # whole means that the package's own setting of the chosen row keeps every word
    name = fitted(name, lambda t: " ".join(lists._name(t, room, has)[1]).split() == t.split())
    return name, value, row.flags


def home():
    """The box's own night: before a band is chosen, for all of them, and when no screen has been drawn."""
    return adapter.stage(adapter.face("", "TimeMachine"))


def _dressed(look):
    """The Night of what a row or a message wears: (collection, screen name, date or None, years or None)."""
    code, name, date, years = look
    return adapter.stage(adapter.View(name, code, date) if date else adapter.face(name, code, years))


def _name(data):
    """The name the words of a message need, or what stands for one that the fonts can not write."""
    name = data.names[0] if data.names else ""
    # an empty name of a room or a network needs a stand-in too; only a favorite may have nothing to say
    if not data.names or readable(name) or data.kind == "fav-added":
        return name
    if data.look:
        return data.look[0]
    return NETWORK if data.kind.startswith("setup-") else SPEAKER


def _words(data):
    """(title, small line, foot lines, moon) of a message. A name too long for its place is cut at a word; the
    places are the package's own, at the smallest size it sets them in."""
    title, small, lines, moon, _ = SAYS[data.kind]
    name = _name(data)
    title = fitted(title.format(name), lambda t: letters.flow_lines(t, letters.CUT, 11, 85, 3)[1])
    keys = tuple(
        (key and fitted(key.format(name), lambda t: letters.BOLD.width(t, 7, 0.4) <= 144),
         fitted(rest.format(name), lambda t: letters.TEXT.width(t, 6.6) <= 148))
        for key, rest in lines)
    return title, small.format(name), keys, moon


def _list_of(message):
    """Which list or question a message is of."""
    data = message.request.data
    return data.level, data.title


class ListPart(Part):
    """A list or a question. `at` is where the highlight is, in rows; it rolls to the row the newest post chose.

    A post for the list that is on keeps the part, so the roll goes on from where it was and no Night is made twice.
    """

    kind = "list"
    covers = True

    def __init__(self, night, message):
        self.night = night
        self._data = None
        self._looks = {}  # the Night of each look, made when the row is first reached
        self._drawn = None  # the time of the last picture, while the highlight rolls
        self.post(message)
        self.at = float(self._data.sel)

    def takes(self, message):
        """Whether `message` says more of this list: the same level, and for a question the same question."""
        return message.kind == self.kind and _list_of(message) == (self._data.level, self._data.title)

    def post(self, message):
        self.message = message  # the newest one, whose own picture stands in if this list can not be drawn
        data = message.request.data
        if self._data is not None:
            self._hold(data.rows)
        self._data = data
        self._items = [_item(data.level, row) for row in data.rows]
        self._wear = None
        if any(row.look for row in data.rows):
            self._wear = lists.Looks([self._maker(row.look) for row in data.rows])
        self._full = None
        if any(row.part is not None for row in data.rows):
            self._full = [row.part for row in data.rows]
        self._head = {}
        if data.level == "confirm":
            self._head = {"head": (_title(data.title), _note(data.small)), "top_room": 46}

    def _hold(self, rows):
        """Keep the highlight on its row when the rows change under it: a favorite goes, a room is found."""
        old = self._data.rows
        near = min(max(round(self.at), 0), len(old) - 1)
        new = next((i for i, row in enumerate(rows) if row.key == old[near].key), near)
        self.at = min(max(self.at + new - near, 0.0), len(rows) - 1.0)

    def _maker(self, look):
        """The Night of a row's look, or what makes it. A row without one wears the list's."""
        if look is None:
            return self.night
        made = self._looks.get(look)
        return made if made is not None else functools.partial(self._dress, look)

    def _dress(self, look):
        night = self._looks.get(look)
        if night is None:
            night = self._looks[look] = _dressed(look)
        return night

    def picture(self, now):
        sel = self._data.sel
        dt = 0.0 if self._drawn is None else now - self._drawn  # after a rest the roll counts one short step
        if self.at != sel:
            self.at = motion.roll(self.at, sel, dt)
        self.still = self.at == sel
        self.moving = not self.still
        self._drawn = None if self.still else now
        return lists.rows(self.night, self._items, self.at, self._wear, full=self._full, **self._head)


class PlainPart(Part):
    """Today's picture of a list or a question, in place of its paper one that failed. It takes every later post of
    the same list, so paper is not tried again for each turn of the knob, and one fault makes one line in the log."""

    kind = "list"
    covers = True
    still = True

    def __init__(self, message):
        self._of = _list_of(message)
        self.post(message)

    def takes(self, message):
        return message.kind == self.kind and _list_of(message) == self._of

    def post(self, message):
        image = message.request.start({}).frame(0).image
        self.image = (image() if callable(image) else image).convert("RGB")

    def picture(self, now):
        return np.asarray(self.image, np.float32)


class MessagePart(Part):
    """A message: what the moon does is the message. Its time runs from the first picture of its title and moon, so
    a new status under the same title finds the bus where it has got to, and a moon that has fallen lies on."""

    kind = "message"
    covers = True

    def __init__(self, night, message):
        data = said(message.request)
        if data.look:
            night = _dressed(data.look)
        elif SAYS[data.kind][4] or data.kind == "switching":  # a band change that names no band: all of them
            night = home()
        self.night = night
        self._since = None
        self.post(message)

    def takes(self, message):
        if message.kind != self.kind:
            return False
        title, _, _, moon = _words(said(message.request))
        return (title, moon) == (self._words[0], self._words[3])

    def post(self, message):
        self._words = _words(said(message.request))

    def picture(self, now):
        if self._since is None:
            self._since = now
        title, small, keys, moon = self._words
        rest = REST.get(moon, math.inf)
        t = min(now - self._since, rest)
        self.still = t == rest
        self.moving = not self.still
        return messages.message(self.night, title, small, keys, moon, t)


class StillPart(Part):
    """A cover with one picture for each post."""

    covers = True
    still = True

    def __init__(self, night, message):
        self.night = night
        self.post(message)

    def takes(self, message):
        return message.kind == self.kind


class VolumePart(StillPart):
    kind = "volume"

    def post(self, message):
        self._level = message.request.data.names[0]

    def picture(self, now):
        return messages.volume(self.night, self._level)


class CodePart(StillPart):
    """The Wi-Fi code, on the box's own night. A phone has to read it, so nothing is ever laid over it."""

    kind = "code"

    def __init__(self, night, message):
        super().__init__(home(), message)

    def post(self, message):
        matrix, self._foot = message.request.data.names
        self._grid = [list(row) for row in matrix]  # the package takes a list of rows of numbers

    def picture(self, now):
        return messages.qr(self.night, self._grid, self._foot)


class CollectingPart(Part):
    """Collecting shows: a moon for each band to load, lit when its shows are in. The walk to the band the loader has
    reached is the part's own, a moon at a time and never past it, so a post in the middle of it goes on from what
    is lit."""

    kind = "collecting"
    covers = True

    def __init__(self, night, message):
        self._looks = {}  # the Night of each band, for its moon
        self._bands = None
        self._lit = None
        self._moved = -math.inf
        self._since = None
        self.post(message)

    def takes(self, message):
        return message.kind == self.kind

    def post(self, message):
        request = message.request
        given = tuple(request.collections)
        # the loader's order names a band where it has got that far; it is never longer than the row of moons
        bands = tuple(request.order)[:len(given)] + given[len(request.order):]
        if bands != self._bands:
            # a Night of its own, and a new one for other bands: the package keeps the moons it drew by how many
            # are lit, not by which bands they are
            self.night, self._bands = home(), bands
            for code in bands:
                if code not in self._looks:
                    self._looks[code] = _dressed(band_look(code))
        self._count = request.count or 0
        self._target = max(0, min(request.done, len(bands) - 1))
        if self._lit is None:
            self._lit = self._target

    def picture(self, now):
        if self._since is None:
            self._since = now
        self._lit = min(self._lit, self._target)
        if self._lit < self._target and now - self._moved >= COLLECT_STEP - 1e-9:
            self._lit, self._moved = self._lit + 1, now
        self.still = not self._bands  # with no band there is no moon to turn
        self.moving = not self.still
        looks = [self._looks[code] for code in self._bands]
        return messages.collecting(self.night, self._count, self._loading(), looks, self._lit, now - self._since)

    def _loading(self):
        """The name of the band whose moon turns, cut at a word where the foot of the screen is too short for it."""
        if not self._bands:
            return ""
        code = self._bands[self._lit]
        name = band_look(code)[1]
        return fitted(name if readable(name) else code, lambda t: letters.TEXT.width(t, 6.2) <= 92)


class InfoPart(StillPart):
    kind = "info"

    def post(self, message):
        values = list(message.request.data.names)
        if not readable(values[0]):
            values[0] = NETWORK
        # the first row ends short of the moon
        self._pairs = [(label, fitted(value, lambda t: letters.TEXT.width(t, 7) <= room))
                       for label, value, room in zip(INFO_LABELS, values, (112, 146, 146, 146))]

    def picture(self, now):
        return messages.info(self.night, self._pairs)
