"""The menus of `UI: gizz`: the levels a Month press opens, as pure state with no thread, file or player call.

`states.Controller` builds one `Menus` and delegates to it. This module imports nothing from `states`
(which imports it) and nothing outside the standard library and `timemachine.ui`, so a handler here can
only post, emit a command for a worker to run, or change a level. `docs/UI.md` ("The menus") lists the levels.
"""
from . import theme
from .screens import RowView

SKIPPED_KINDS = ("muted", "searching")  # rows the knob steps over; a Select press on them does nothing
LEVELS = ("menu", "artist", "speaker", "confirm", "info", "update", "switching", "power", "thisday", "volume")
# The S10 rows in order: (name, action). The action names the Controller handler that a press runs.
MAIN = (("ARTIST", "artist"), ("SPEAKER", "speaker"), ("RANDOM SHOW", "random"), ("THIS DAY", "thisday"),
        ("TOUR MODE", "tour"), ("TAPES", "tapes"), ("VISUALS", "visuals"), ("VOLUME", "volume"), ("INFO", "info"),
        ("WI-FI", "wifi"), ("UPDATE", "update"), ("RESTART", "restart"), ("SHUT DOWN", "shutdown"), ("BACK", "back"))
CONFIRMS = {  # what -> (title, question, note, yes)
    "restart": ("Restart", "Restart?", "Back in about a minute.", "Restart"),
    "shutdown": ("Shut down", "Shut down?", "The music will stop.", "Shut down"),
    "wifi": ("Wi-Fi", "Set up Wi-Fi?", "Music stops while you set up Wi-Fi", "Set up"),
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


def main_rows(band, speaker, count, iso, visuals, *, today, today_count, tour, jack, level):
    """The fourteen rows of S10 with their values. `today` is (month, day). TAPES is muted with fewer than two
    tapes on the date, THIS DAY with no show on today's date, VOLUME when the output is not the headphone jack."""
    values = {
        "ARTIST": band, "SPEAKER": speaker, "RANDOM SHOW": "Surprise me", "THIS DAY": this_day_value(*today, today_count),
        "TOUR MODE": tour_value(tour), "TAPES": tapes_value(count, iso),
        "VISUALS": "Full-screen art: " + ("On" if visuals else "Off"), "VOLUME": volume_value(jack, level),
        "INFO": "Wi-Fi, IP address, version",
        "WI-FI": "Set up a network", "UPDATE": "Get the latest version", "RESTART": "Restart the Time Machine",
        "SHUT DOWN": "Turn off safely", "BACK": "Back to the music",
    }
    muted = {"tapes": count < 2, "thisday": today_count == 0, "volume": not jack}
    rows = []
    for name, action in MAIN:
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
