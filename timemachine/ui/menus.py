"""The menus of `UI: gizz`: the levels a Month press opens, as pure state with no thread, file or player call.

`states.Controller` builds one `Menus` and delegates to it. This module imports nothing from `states`
(which imports it) and nothing outside the standard library and `timemachine.ui`, so a handler here can
only post, emit a command for a worker to run, or change a level. `docs/UI.md` ("The menus") lists the levels.
"""
from collections import namedtuple

from . import theme
from .screens import RowView

SKIPPED_KINDS = ("muted", "searching")  # rows the knob steps over; a Select press on them does nothing
LEVELS = ("menu", "artist", "speaker", "confirm", "info", "update", "switching", "power", "thisday", "volume", "favorites")
# The S10 rows in order: (name, action). The action names the Controller handler that a press runs.
MAIN = (("ARTIST", "artist"), ("SPEAKER", "speaker"), ("RANDOM SHOW", "random"), ("FAVORITES", "favorites"),
        ("THIS DAY", "thisday"), ("TOUR MODE", "tour"), ("TAPES", "tapes"), ("VISUALS", "visuals"), ("VOLUME", "volume"), ("INFO", "info"),
        ("WI-FI", "wifi"), ("UPDATE", "update"), ("RESTART", "restart"), ("SHUT DOWN", "shutdown"), ("BACK", "back"))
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
    muted = {"tapes": count < 2, "thisday": today_count == 0, "volume": not jack}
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
