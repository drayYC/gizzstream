"""The menus of `UI: gizz`: the levels a Month press opens, as pure state with no thread, file or player call.

`states.Controller` builds one `Menus` and delegates to it. This module imports nothing from `states`
(which imports it) and nothing outside the standard library and `timemachine.ui`, so a handler here can
only post, emit a command for a worker to run, or change a level. `docs/UI.md` ("The menus") lists the levels.
"""
from collections import namedtuple

from . import theme
from .anim import ListData, Row
from .screens import RowView
from .text import one_line, tape_row

SKIPPED_KINDS = ("muted", "searching")  # rows the knob steps over; a Select press on them does nothing
LEVELS = ("menu", "settings", "artist", "speaker", "confirm", "info", "update", "switching", "power", "thisday", "volume",
          "favorites")
# The S10 rows in order: (name, action). The action names the Controller handler that a press runs.
MAIN = (("ARTIST", "artist"), ("SPEAKER", "speaker"), ("RANDOM SHOW", "random"), ("FAVORITES", "favorites"),
        ("THIS DAY", "thisday"), ("TOUR MODE", "tour"), ("TAPES", "tapes"), ("VISUALS", "visuals"), ("VOLUME", "volume"), ("INFO", "info"),
        ("WI-FI", "wifi"), ("UPDATE", "update"), ("RESTART", "restart"), ("SHUT DOWN", "shutdown"), ("BACK", "back"))
# The rows of the paper look's two levels, in the same form. The order, and which level holds a row, are here only.
PAPER_MENU = {
    "menu": (("Random show", "random"), ("This day", "thisday"), ("Favorites", "favorites"), ("Artist", "artist"),
             ("Tapes", "tapes"), ("Speaker", "speaker"), ("Volume", "volume"), ("Tour mode", "tour"),
             ("Settings", "settings"), ("Back", "back")),
    "settings": (("Visuals", "visuals"), ("Wi-Fi", "wifi"), ("Info", "info"), ("Update", "update"),
                 ("Restart", "restart"), ("Shut down", "shutdown"), ("Back", "back")),
}
CONFIRMS = {  # what -> (title, question, note, yes)
    "restart": ("Restart", "Restart?", "Back in about a minute.", "Restart"),
    "shutdown": ("Shut down", "Shut down?", "The music will stop.", "Shut down"),
    "wifi": ("Wi-Fi", "Set up Wi-Fi?", "Music stops while you set up Wi-Fi", "Set up"),
    "remove": ("Favorites", "Remove it?", "Deletes the copy on this box.", "Remove"),
}
ALL_BANDS = "All bands"
VOLUME_STEP = 5  # volume points per knob detent


def tapes_value(count, iso):
    """The second line of TAPES: the count and the date, or why the row is muted."""
    if not count:
        return "No show on this date"
    if count == 1:
        return "Only one for this date"
    return f"{count} for {theme.MON[int(iso[5:7]) - 1].title()} {int(iso[8:10])} {iso[:4]}"


def this_day_value(month, day, count):
    """The second line of THIS DAY: today's date and how many shows fall on it."""
    date = f"{theme.MON[month - 1].title()} {day}"
    if not count:
        return f"No shows on {date}"
    return f"{date}: {count} show" + ("" if count == 1 else "s")


def tour_value(on):
    return "On: next show plays after" if on else "Off: stop at the end"


def volume_value(jack, level):
    return f"Headphone jack: {level}" if jack else "Set in the Sonos app"


def favorites_value(count):
    """The second line of FAVORITES. With none saved it says how a show is saved."""
    if not count:
        return "Hold YEAR to save a show"
    return f"{count} show" + ("" if count == 1 else "s")


def parent(action, paper):
    """The level that holds the row of `action`. Today's look has the one; "back" is in both, so it has no parent."""
    if paper:
        for level, rows in PAPER_MENU.items():
            if any(held == action for _, held in rows):
                return level
    return "menu"


def level_actions(level, paper, favorites=True):
    """The (name, action) pairs of a level in the order of its rows, so a press can go by place. Without
    `favorites` there is no row for them, as in the rows."""
    rows = PAPER_MENU[level] if paper else MAIN
    return tuple(pair for pair in rows if favorites or pair[1] != "favorites")


def _muted(count, today_count, jack):
    """The rows the knob steps over: the same in both looks."""
    return {"tapes": count < 2, "thisday": today_count == 0, "volume": not jack}


def paper_rows(menu_level, band, speaker, count, iso, visuals, *, today, today_count, tour, jack, level,
               favorites=None, foreign=False):
    """The rows of "menu" or "settings" in the paper look as `Row`s; the facts are those of `main_rows`."""
    values = {
        "random": "Surprise me", "thisday": this_day_value(*today, today_count),
        "favorites": None if favorites is None else favorites_value(favorites), "artist": band,
        "tapes": "Not for this favorite" if foreign else tapes_value(count, iso), "speaker": speaker,
        "volume": volume_value(jack, level), "tour": "On: play the next show" if tour else "Off: stop at the end",
        "settings": "Wi-Fi, update, power", "back": "Back to the music" if menu_level == "menu" else "",
        "visuals": "Full-screen art: " + ("on" if visuals else "off"), "wifi": "Set up a network",
        "info": "Address and version", "update": "Get the latest version", "restart": "Back in about a minute",
        "shutdown": "Turn off safely",
    }
    muted = _muted(count, today_count, jack)
    return tuple(Row((action,), name, values[action], "dim" if muted.get(action) else "")
                 for name, action in level_actions(menu_level, True, favorites is not None))


def row_view(row):
    """A menu `Row` as the knob and today's drawing take it."""
    kind = "back" if row.key == ("back",) else "muted" if row.flags == "dim" else "item"
    return RowView(row.name, row.value, kind)


def main_rows(band, speaker, count, iso, visuals, *, today, today_count, tour, jack, level, favorites=None,
              foreign=False):
    """The rows of S10 with their values. `today` is (month, day). `favorites` is how many shows are saved, or
    None for a box without favorites, which has no FAVORITES row. `foreign` is True when the menu is about a
    favorite of a band that is not chosen, which has no tapes to pick. TAPES is muted then and with fewer than two
    tapes on the date, THIS DAY with no show on today's date, VOLUME when the output is not the headphone jack."""
    values = {
        "ARTIST": band, "SPEAKER": speaker, "RANDOM SHOW": "Surprise me",
        "FAVORITES": None if favorites is None else favorites_value(favorites), "THIS DAY": this_day_value(*today, today_count),
        "TOUR MODE": tour_value(tour), "TAPES": "Not for this favorite" if foreign else tapes_value(count, iso),
        "VISUALS": "Full-screen art: " + ("On" if visuals else "Off"), "VOLUME": volume_value(jack, level),
        "INFO": "Wi-Fi, IP address, version",
        "WI-FI": "Set up a network", "UPDATE": "Get the latest version", "RESTART": "Restart the Time Machine",
        "SHUT DOWN": "Turn off safely", "BACK": "Back to the music",
    }
    muted = _muted(count, today_count, jack)
    rows = []
    for name, action in MAIN:
        if values[name] is None:
            continue
        kind = "back" if action == "back" else ("muted" if muted.get(action) else "item")
        rows.append(RowView(name, values[name], kind))
    return tuple(rows)


def thisday_rows(shows, names, venues):
    """One row per show of the day, the band over "<year> · <venue>" (`...` until the venue is known), then BACK.

    shows: (iso, shownum, artist) as `Snapshot.shows_on` gives them. names and venues: parallel to shows.
    """
    rows = [RowView(name, f"{iso[:4]} \u00b7 {venue or '...'}") for (iso, _, _), name, venue in zip(shows, names, venues)]
    rows.append(RowView("BACK", "", "back"))
    return tuple(rows)


# A row of the Favorites list. `key` says which row it is when the list is rebuilt, so the highlight can follow
# it; `show` is the (band, iso) the row is about, or None.
Item = namedtuple("Item", "key row show", defaults=(None,))
COPY_TEXT = {"waiting": "Waiting to save", "full": "Card is full", "streams": "Streams only"}


def _short_date(iso):
    """5/8/1977: the second line has no room for leading zeros."""
    return f"{int(iso[5:7])}/{int(iso[8:10])}/{iso[:4]}"


def _favorite_value(fav):
    """The date, then the venue of a saved show or how its copy stands."""
    if fav.state == "saving":
        rest = f"Saving {fav.pct}%"
    else:
        rest = COPY_TEXT.get(fav.state, fav.venue)
    return f"{_short_date(fav.iso)} \u00b7 {rest}" if rest else _short_date(fav.iso)


def favorites_items(this, favs, overrides=None):
    """The rows of the Favorites list. `this` is the (band, iso) of the show the box is on, or None; `favs` are
    the saved shows as the copier posts them, newest first."""
    items = []
    if len(favs) >= 2:
        items.append(Item(("random",), RowView("RANDOM FAVORITE", "Surprise me")))
    if this:
        band, iso = this
        saved = any((f.band, f.iso) == this for f in favs)
        value = f"{_short_date(iso)} \u00b7 {theme.band(band, overrides)[0]}"
        items.append(Item(("this",), RowView("REMOVE THIS SHOW" if saved else "SAVE THIS SHOW", value), this))
    items += [Item(("fav", f.band, f.iso),
                   RowView(theme.band(f.band, overrides)[0], _favorite_value(f), "favorite"), (f.band, f.iso))
              for f in favs]
    items.append(Item(("back",), RowView("BACK", "", "back")))
    return tuple(items)


def first_favorite(items):
    """Where the highlight starts: the first favorite, else the first row."""
    return next((i for i, item in enumerate(items) if item.key[0] == "fav"), 0)


def follow(old, new, sel):
    """The row of `new` for the highlight that was on row `sel` of `old`: the same row, else the one that moved
    into its place."""
    keys = [item.key for item in new]
    if old[sel].key in keys:
        return keys.index(old[sel].key)
    gone_above = sum(item.key not in keys for item in old[:sel])
    return max(0, min(len(new) - 1, sel - gone_above))


def current_band(installed, chosen, overrides=None):
    """The text of the Artist row in use, or None: ALL BANDS when the chosen bands are the installed ones (so with
    one band installed it always wins), else the one band chosen. A part of the installed bands is no row."""
    if set(chosen) == set(installed):
        return ALL_BANDS
    if len(chosen) == 1:
        return theme.band(chosen[0], overrides)[0]
    return None


def band_label(installed, chosen, overrides=None):
    """The ARTIST value: the row in use, or the number of bands chosen when that is a part of the installed ones."""
    return current_band(installed, chosen, overrides) or f"{len(chosen)} bands"


def artist_rows(installed, overrides=None):
    """ALL BANDS, the installed bands by screen name, then BACK."""
    rows = [RowView(ALL_BANDS, "", "item", "TimeMachine", tuple(theme.NEUTRAL), "swirl")]
    rows += [RowView(theme.band(c, overrides)[0], "", "item", c, tuple(theme.band(c, overrides)[2]))
             for c in installed_names(installed, overrides)]
    rows.append(RowView("BACK", "", "back"))
    return tuple(rows)


def installed_names(installed, overrides=None):
    """The installed collections as the Artist list orders them: by screen name, without regard to case."""
    return sorted(installed, key=lambda c: (theme.band(c, overrides)[0].lower(), c))


def speaker_rows(rooms, searching=False):
    """THIS BOX, the rooms in the order found, then LOOKING while a search runs (SEARCH AGAIN is hidden then) or
    NO SONOS FOUND when it found none, SEARCH AGAIN, and BACK. The text of LOOKING has no dots: the view adds them."""
    rows = [RowView("THIS BOX"), *(RowView(r) for r in rooms)]
    if searching:
        rows.append(RowView("Looking", "", "searching"))
    else:
        if not rooms:
            rows.append(RowView("NO SONOS FOUND", "", "muted"))
        rows.append(RowView("SEARCH AGAIN"))
    rows.append(RowView("BACK", "", "back"))
    return tuple(rows)


def confirm_rows(yes):
    return (RowView("CANCEL"), RowView(yes.upper()))


INFO_LABELS = (("Wi-Fi", "wifi"), ("IP address", "ip"), ("Version", "version"), ("MAC address", "mac"))
INFO_FIELDS = tuple(key for _, key in INFO_LABELS)


def info_pairs(values=None):
    """The labels of S12 with `...` where a reader has not answered yet."""
    values = values or {}
    return [(label, values.get(key, "...")) for label, key in INFO_LABELS]


# ---- What the lists say in the paper look
#
# Each function says the rows of one list in the order of today's `RowView`s, so one highlight serves both looks.
# A row is told apart by its place or by what it stands for, never by its text: a room may be called "Back".

PAPER_NOTES = {"wifi": "The music stops while you do."}  # where the design words a question's note differently
# A show of the day whose venue says nothing. The design's words where there is less room: its longer ones are wider
# than a row's second line and would be cut in every such row
UNSAID = "Venue not known"
# `text.tape_row`'s kind names as the design writes them
TAPE_KINDS = {"SOUNDBOARD": "Soundboard", "MATRIX": "Matrix", "AUDIENCE": "Audience", "FM": "FM broadcast",
              "WEBCAST": "Webcast", "RECORDING": "Recording"}
BACK_ROW = Row(("back",), "Back")


def band_look(collection, overrides=None, iso=None):
    """What a row of a band wears: (collection, screen name, (month, day, year) or None, years or None)."""
    date = None if iso is None else (int(iso[5:7]), int(iso[8:10]), int(iso[:4]))
    return (collection, theme.band(collection, overrides)[0], date, theme.year_range(collection, overrides))


def menu_data(level, views, sel, favorites, chosen=()):
    """"menu" or "settings", from the views `row_view` made of the `paper_rows`."""
    band = chosen[0] if len(chosen) == 1 else ""
    rows = tuple(Row((action,), view.text, view.value, "dim" if view.kind == "muted" else "",
                     code=band if action == "artist" else "")
                 for (_, action), view in zip(level_actions(level, True, favorites), views))
    return ListData(level, rows, sel)


def thisday_data(shows, venues, read, sel, overrides=None):
    """`venues` and `read` run parallel to `shows`. A row with a venue says only its year: the drawing writes the
    hall and town after it from the raw line."""
    rows = []
    for (iso, _, band), venue, known in zip(shows, venues, read):
        look = band_look(band, overrides, iso)
        value = iso[:4] if venue else f"{iso[:4]}  " + (UNSAID if known else "...")
        rows.append(Row(("show", band, iso), look[1], value, look=look, venue=venue or None))
    return ListData("thisday", (*rows, BACK_ROW), sel)


def favorites_data(items, favs, loaded, sel, overrides=None):
    """`items` as `favorites_items` made them from `favs`; `loaded` is the row of the loaded show, or None. A saved
    copy with a venue says only its date, as a show of the day says only its year."""
    facts = {(f.band, f.iso): f for f in favs}
    shows = {item.key[0]: item.show for item in reversed(items)}  # the first of each sort of row
    # Random favorite and Back have no show of their own: they wear the look of this show, else of the newest one
    shared = shows.get("this") or shows.get("fav")
    shared = None if shared is None else band_look(shared[0], overrides, shared[1])
    rows = []
    for i, item in enumerate(items):
        sort = item.key[0]
        if sort == "random":
            rows.append(Row(item.key, "Random favorite", f"One of your {len(favs)}", look=shared))
        elif sort == "back":
            rows.append(Row(item.key, "Back", look=shared))
        elif sort == "this":
            band, iso = item.show
            look = band_look(band, overrides, iso)
            name = "Remove this show" if item.show in facts else "Save this show"
            rows.append(Row(item.key, name, f"{_short_date(iso)}  {look[1]}", look=look))
        else:
            fav = facts[item.show]
            look = band_look(fav.band, overrides, fav.iso)
            date, venue, part = _short_date(fav.iso), None, 0.0
            if fav.state == "saved":
                venue, part = fav.venue or None, None
                value = date if venue else f"{date}  On the road"
            elif fav.state == "saving" and fav.pct > 0:
                value, part = f"{date}  Saving {fav.pct}%", fav.pct / 100
            else:
                value = f"{date}  {COPY_TEXT.get(fav.state, COPY_TEXT['waiting'])}"
            rows.append(Row(item.key, look[1], value, "on" if i == loaded else "", look, part, venue))
    return ListData("favorites", tuple(rows), sel)


def artist_data(installed, chosen, sel, overrides=None):
    every = set(chosen) == set(installed)
    one = chosen[0] if len(chosen) == 1 and not every else None
    rows = [Row(("all",), ALL_BANDS, flags="on" if every else "")]
    for c in installed_names(installed, overrides):
        look = band_look(c, overrides)
        rows.append(Row(("band", c), look[1], flags="on" if c == one else "", look=look))
    return ListData("artist", (*rows, BACK_ROW), sel)


def speaker_data(rooms, searching, speaker, sel, switching=False):
    """`speaker` is the output in use, "This box" for the jack. `switching`: row `sel` says that the box is at it,
    and keeps its key so that the highlight stays."""
    jack = speaker == "This box"
    rows = [Row(("box",), "This box", "Headphone jack", "on" if jack else "")]
    seen, used = {}, jack
    for name in rooms:
        seen[name] = seen.get(name, 0) + 1
        on = not used and name.upper() == speaker.upper()
        used = used or on
        rows.append(Row(("room", name, seen[name]), name, flags="on" if on else ""))
    if searching:
        rows.append(Row(("looking",), "Looking...", flags="dim"))
    else:
        if not rooms:
            rows.append(Row(("none",), "No Sonos found", flags="dim"))
        rows.append(Row(("search",), "Search again"))
    rows.append(BACK_ROW)
    if switching:
        rows[sel] = Row(rows[sel].key, "Looking...", flags="dim")
    return ListData("speaker", tuple(rows), sel)


def confirm_data(what, sel):
    _, question, note, yes = CONFIRMS[what]
    rows = (Row(("cancel",), "Cancel"), Row(("yes",), yes))
    return ListData("confirm", rows, sel, question, PAPER_NOTES.get(what, note))


def _tape_value(rest, stars, reviews):
    if stars is None or not reviews:
        return f"Not rated  {rest}"
    return (stars, f"{reviews:,} review" + ("" if reviews == 1 else "s"))


def tapes_data(ids, facts, playing, sel):
    """`facts` is `(kind, stars, reviews)` per tape, or None until the date is read; `playing` the row in use."""
    facts = facts if facts is not None else ((None, None, 0),) * len(ids)
    names = [TAPE_KINDS[tape_row(i, kind)[0]] for i, (kind, _, _) in zip(ids, facts)]
    seen, rows = {}, []
    for i, (identifier, name, (_, stars, reviews)) in enumerate(zip(ids, names, facts)):
        seen[name] = seen.get(name, 0) + 1
        label = f"{name} {seen[name]}" if names.count(name) > 1 else name
        text = one_line(identifier)
        rest = text.partition(".")[2] or text
        rows.append(Row(("tape", identifier), label, _tape_value(rest, stars, reviews), "on" if i == playing else ""))
    rows.append(Row(("back",), "Back", "Keep the current tape"))
    return ListData("tapes", tuple(rows), sel)


def bands_data(bands, counts, iso, sel, overrides=None):
    rows = []
    for band, n in zip(bands, counts):
        look = band_look(band, overrides, iso)
        rows.append(Row(("band", band), look[1], f"{n} tape" + ("" if n == 1 else "s"), look=look))
    return ListData("bands", (*rows, BACK_ROW), sel)


class Menus:
    """Where in the menu the box is: the origin it opened from and the row each level had last."""

    def __init__(self):
        self.origin = None
        self.sel = {}

    def open(self, origin):
        self.origin, self.sel = origin, {}

    def at(self, level):
        return self.sel.get(level, 0)

    def move(self, level, rows, direction):
        """One row in `direction`; True when the highlight moved."""
        sel = next_row(rows, self.at(level), direction)
        moved = sel != self.at(level)
        self.sel[level] = sel
        return moved


def next_row(rows, sel, direction):
    """The row a knob detent moves to: one row, whatever the knob's `steps`, with a hard stop at both ends.

    Muted and searching rows are stepped over. When none is left in that direction the highlight stays on
    `sel`. `rows` need only a `kind` each, so any row view fits. `direction` is the sign of the turn."""
    if direction == 0:
        return sel
    step = 1 if direction > 0 else -1
    row = sel + step
    while 0 <= row < len(rows):
        if rows[row].kind not in SKIPPED_KINDS:
            return row
        row += step
    return sel
