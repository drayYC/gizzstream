"""What the paper look lays over a screen: its lists and questions, drawn by `papermoon` from the data of a request.

A cover is a part that takes the place of a screen for a while. The scene keeps that screen and puts it back, so a
cover draws from its own message and touches nothing of what is under it. All of it runs on `ui-renderer`.
"""
import functools

from .papermoon import adapter, letters, lists, motion, places

NOWHERE = "On the road"  # a saved show whose venue says nothing
UNSAID = "The tape doesn't say where"  # the same, for a show of the day
SPEAKER = "Speaker"  # a room whose name the fonts have no letter of
ROOM, BULB = 118, 9  # the pixels for a row's name, and what the lit bulb of the row in use takes of them
FOOT, STARS = 126, (8.0, 54.0)  # where a second line ends, and where it starts without and with stars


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
    if whole(text):
        return text
    words = text.split()
    while len(words) > 1:
        words.pop()
        cut = " ".join(words) + "…"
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


def _title(text):
    return fitted(text, lambda t: letters.flow_lines(t, letters.CUT, 15, 146, 1)[1])


def _note(text):
    return fitted(text, lambda t: letters.TEXT.width(t, 7) <= 146)


def _item(level, row):
    """`row` as `lists.rows` takes it: (name, second line, flags)."""
    name, value = row.name, row.value
    if not readable(name):
        name = SPEAKER if row.key[0] == "room" else row.look[0] if row.look else name
    if row.venue is not None:
        # not cut here: `papermoon` gives up the last parts at the commas and keeps the town
        value = f"{value}  {_place(row.venue) or (UNSAID if level == 'thisday' else NOWHERE)}"
    else:
        stars, text = value if isinstance(value, tuple) else (None, value)
        if row.look and text and not readable(row.look[1]):
            text = text.replace(row.look[1], row.look[0])
        elif row.key == ("speaker",) and text and not readable(text):
            text = SPEAKER
        room = FOOT - STARS[stars is not None]
        text = fitted(text, lambda t: letters.TEXT.width(t, 7) <= room)
        value = text if stars is None else (stars, text)
    room, has = ROOM - (BULB if "on" in row.flags else 0), bool(value)
    # whole means that the package's own setting of the chosen row keeps every word
    name = fitted(name, lambda t: " ".join(lists._name(t, room, has)[1]).split() == t.split())
    return name, value, row.flags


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
        if message.kind != self.kind:
            return False
        data = message.request.data
        return (data.level, data.title) == (self._data.level, self._data.title)

    def post(self, message):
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
            code, name, date, years = look
            view = adapter.View(name, code, date) if date else adapter.face(name, code, years)
            night = self._looks[look] = adapter.stage(view)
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
