"""Sample data and shared checks for the screen tests and the render tool.

`SCREENS` and `STRIPS` hold the call behind each reference picture. The functions of `timemachine.ui.screens`
are looked up when a sample is called, not when this module is imported, so a test that breaks one is seen.
The limits and the one comparison function are here so that the tests and the tool cannot disagree.
"""
import math
from dataclasses import replace
from pathlib import Path

import numpy as np
from PIL import Image, features

from timemachine import showdata
from timemachine.ui import screens, theme, viz
from timemachine.ui.theme import BANDS, MON, NEUTRAL, band
from timemachine.wifi import qr

RAQM_MESSAGE = (
    "raqm text layout is off, so text spacing cannot match the references. "
    "On a Mac: brew install fribidi. See DEVELOP.md."
)

REFERENCES = Path(__file__).resolve().parent / "reference" / "ui"

# The limits of every comparison. None is ever loosened.
MEAN_LIMIT = 2  # the mean difference of each channel must be under this, of 255
PIXEL_DELTA = 24  # a pixel is clearly different when a channel differs by more than this
PIXEL_LIMIT = 10  # and fewer than this many pixels may be


def raqm_problem():
    """None when Pillow has raqm text layout, else the message that says what to install.

    The check runs on every call, not at import, so a test can switch it off.
    """
    return None if features.check("raqm") else RAQM_MESSAGE


class Difference:
    """The result of one comparison: the largest channel mean, the count of clearly different pixels, the verdict."""

    def __init__(self, mean, pixels, frame=None):
        self.mean = mean
        self.pixels = pixels
        self.frame = frame  # for a strip, the worst frame
        self.ok = mean < MEAN_LIMIT and pixels < PIXEL_LIMIT

    def __repr__(self):
        where = "" if self.frame is None else f" in frame {self.frame}"
        return f"mean {self.mean:.3f} (limit {MEAN_LIMIT}), {self.pixels} clearly different pixels (limit {PIXEL_LIMIT}){where}"


def compare(reference, picture):
    """Compare a picture with a reference of the same size; a different size is a failure."""
    if reference.size != picture.size:
        return Difference(255.0, reference.width * reference.height)
    a = np.asarray(reference.convert("RGB"), np.int16)
    b = np.asarray(picture.convert("RGB"), np.int16)
    delta = np.abs(a - b)
    return Difference(float(delta.mean(axis=(0, 1)).max()), int((delta.max(axis=2) > PIXEL_DELTA).sum()))


def compare_strip(reference, frames):
    """Compare every frame of a strip (frames stacked downwards) with its own slice of the reference.

    The result is the worst frame, so one bad frame cannot hide in an average.
    """
    if not frames or reference.width != frames[0].width or reference.height != frames[0].height * len(frames):
        return Difference(255.0, reference.width * reference.height)
    h = frames[0].height
    results = [compare(reference.crop((0, i * h, reference.width, (i + 1) * h)), f) for i, f in enumerate(frames)]
    worst = max(range(len(results)), key=lambda i: (not results[i].ok, results[i].pixels, results[i].mean))
    # The largest mean and the largest count may come from different frames; every frame has its own verdict,
    # and the strip is under both limits exactly when its largest values are.
    return Difference(max(r.mean for r in results), max(r.pixels for r in results), worst)


# ---------------------------------------------------------------- the shows and rows of the design's samples

GD = screens.ShowView(
    collection="GratefulDead", date=(5, 8, 1977), venue="Barton Hall, Cornell University, Ithaca, NY",
    track="Playing in the Band > Uncle John's Band > Morning Dew", n=12, N=22, frac=.3, sbd=True, tapes=9)
KG = screens.ShowView(
    collection="KingGizzardAndTheLizardWizard", date=(9, 14, 2024), venue="Forest Hills Stadium, Queens, NY",
    track="The Dripping Tap", n=3, N=14, frac=.55, flac=True, room="Living Room + Kitchen")
PH = screens.ShowView(
    collection="Phish", date=(12, 31, 1995), venue="Madison Square Garden, New York, NY",
    track="Audio Track", n=7, N=19, frac=.8, flac=True, room="Master Bedroom")
WSP = screens.ShowView(
    collection="WidespreadPanic", date=(4, 18, 1998), venue="", track="03 Chilly Water", n=3, N=24, frac=.1)
OSEES = screens.ShowView(
    collection="Osees", date=(6, 2, 2019), venue="Levitation, Austin, TX", track="Set Break", n=9, N=16, frac=.5)
GD_YEARS = {1965: 5, 1966: 20, 1967: 60, 1968: 140, 1969: 145, 1970: 142, 1971: 110, 1972: 90, 1973: 80, 1974: 40,
            1976: 45, 1977: 60, 1978: 85, 1979: 82, 1980: 75, 1981: 72, 1982: 68, 1983: 62, 1984: 66, 1985: 72,
            1986: 48, 1987: 85, 1988: 75, 1989: 73, 1990: 80, 1991: 78, 1992: 57, 1993: 84, 1994: 84, 1995: 47}
MAY77 = {1, 3, 4, 5, 7, 8, 9, 11, 12, 13, 15, 17, 18, 19, 21, 22, 25, 26, 28}
ALL = list(BANDS)
MANY = ALL + [  # 26 bands, as many as the artists list holds; the ones the theme does not know get a derived color
    "AllmanBrothersBand", "JerryGarciaBand", "Osees", "RailroadEarth", "GreenskyBluegrass", "TedeschiTrucksBand",
    "Ratdog", "Drive-ByTruckers", "Ween", "LittleFeat", "DerekTrucksBand", "GovtMule", "PerpetualGroove",
    "KarlDensonsTinyUniverse", "Lettuce", "MyMorningJacket", "GalacticFunk", "PigeonsPlayingPingPong"]
GD_ACC = band("GratefulDead")[1]
Row = screens.RowView
MAIN_ROWS = [Row(*r) for r in [
    ("Artist", "Grateful Dead"), ("Speaker", "Living Room + Kitchen"), ("Random show", "Surprise me"),
    ("Favorites", "12 shows"),
    ("This day", "Dec 17: 6 shows"), ("Tour mode", "Off: stop at the end"), ("Tapes", "9 for May 8 1977"),
    ("Visuals", "Full-screen art: On"), ("Volume", "Headphone jack: 80"), ("Info", "Wi-Fi, IP address, version"),
    ("Wi-Fi", "Set up a network"), ("Update", "Get the latest version"), ("Restart", "Restart the Time Machine"),
    ("Shut down", "Turn off safely"), ("Back", "Back to the music")]]
THIS_DAY_ROWS = [Row(*r) for r in [
    ("Grateful Dead", "1977 \u00b7 Winterland Arena, San Francisco, CA"), ("Grateful Dead", "1985 \u00b7 ..."),
    ("Grateful Dead", "1993 \u00b7 ..."), ("Osees", "2019 \u00b7 Levitation, Austin, TX"), ("Phish", "2023 \u00b7 ...")]] + [Row("Back", kind="back")]
# The Dial of a date every loaded band can be on: the shows per year of all bands together, bars of mixed height.
ALL_BANDS_YEARS = {1965: 8, 1966: 30, 1967: 90, 1968: 210, 1969: 260, 1970: 300, 1971: 240, 1972: 170, 1973: 150,
                   1974: 70, 1976: 85, 1977: 120, 1978: 140, 1979: 130, 1980: 110, 1985: 95, 1990: 60, 1995: 75,
                   2000: 20, 2005: 35, 2010: 12, 2015: 40, 2019: 90, 2022: 130, 2024: 160}
# The rows `_post_bandpick` builds for a date two bands played, then BACK.
BAND_PICK_ROWS = (Row(band("GratefulDead")[0], "3 TAPES"), Row(band("Phish")[0], "1 TAPE"), Row("BACK", "", "back"))
# A favorite on each screen that draws one. The full name is one a user can give the band in the options.
KG_FULL_NAME = {"KingGizzardAndTheLizardWizard": {"name": "King Gizzard & The Lizard Wizard"}}
# A band the theme does not know, so it is named after its collection: too long for the Dial's top row.
LONG_BAND = replace(GD, collection="KarlDensonsTinyUniverse", date=(5, 8, 2009), venue="Belly Up, Solana Beach, CA",
                    tapes=1, fav=True)
LONG_BAND_YEARS = {2001: 20, 2004: 35, 2007: 60, 2009: 45, 2012: 50, 2016: 30, 2019: 40, 2023: 25}
WSP_DIAL = replace(GD, collection="WidespreadPanic", date=(4, 18, 1998), venue="Fox Theatre, Atlanta, GA", fav=True)
WSP_YEARS = {1990: 40, 1993: 70, 1995: 90, 1997: 110, 1998: 100, 2000: 85, 2005: 60, 2012: 45, 2020: 30}
# Favorites lists, as the menu is to build them: the value of a favorite is its date and its venue or state.
FAV_GD = Row("Grateful Dead", "5/8/1977 \u00b7 Barton Hall, Ithaca, NY", "favorite")
FAV_PHISH = Row("Phish", "12/31/1995 \u00b7 Madison Square Garden", "favorite")
FAV_ROWS = [Row("Random favorite", "Surprise me"), Row("Remove this show", "12/31/1995 \u00b7 Phish"), FAV_GD,
            FAV_PHISH, Row("Back", kind="back")]
FAV_STATUS_ROWS = [Row("Random favorite", "Surprise me"),
                   Row("Grateful Dead", "5/8/1977 \u00b7 Saving 40%", "favorite"),
                   Row("Phish", "12/31/1995 \u00b7 Card is full", "favorite"),
                   Row("King Gizzard", "9/14/2024 \u00b7 Streams only", "favorite"), Row("Back", kind="back")]
FAV_EMPTY_ROWS = [Row("Save this show", "5/8/1977 \u00b7 Grateful Dead"), Row("Back", kind="back")]
SETUP_SSID = "TimeMachine-AB12"
SETUP_MATRIX = qr.matrix(qr.join_text(SETUP_SSID))  # made by the code the box uses, never typed in
SETUP_TITLE = ("WI-FI", "SETUP")
ARTISTS = ([Row("All bands", collection="TimeMachine", palette=NEUTRAL, scene="swirl")]
           + [Row(band(c)[0], collection=c) for c in ALL] + [Row("Back", kind="back")])
SPEAKERS_SEARCH = [Row("This box"), Row("Living Room"), Row("Looking", kind="searching"), Row("Back", kind="back")]
SPEAKERS = [Row("This box"), Row("Living Room"), Row("Master Bedroom"), Row("Living Room + Kitchen"),
            Row("Search again"), Row("Back", kind="back")]
SPEAKERS_NONE = [Row("This box"), Row("No Sonos found", kind="muted"), Row("Search again"), Row("Back", kind="back")]
TAPES = ["gd1977-05-08.sbd.hicks.4982.sbeok.shnf", "gd1977-05-08.sbd.miller.97065.sbeok.flac16",
         "gd77-05-08.aud.vernon.9999.sbeok.shnf", "gd1977-05-08.mtx.seamons.91237.flac16",
         "gd1977-05-08.aud.moore.berger.28354.sbeok.flac16", "gd1977-05-08.fm.gmb.96581.flac16",
         "gd1977-05-08.sbd.unknown.11830.shnf", "gd77-05-08.aud.popi.8351.sbeok.shnf",
         "gd1977-05-08.137684.sirmick.flac24"]
# Kind, stars and review count per row of the tape list: 5, 3.5 and 0 stars, then a tape nobody has rated.
TAPE_ROWS = [(showdata.SBD, 5.0, 12), (showdata.MATRIX, 3.5, 4), (showdata.AUD, 0.0, 2), (showdata.UNKNOWN, None, 0)]
INFO_PAIRS = [("Wi-Fi", "Ensor Home 5G"), ("IP address", "192.168.1.42"),
              ("Version", "gizzstream 2.0 (7669dfe)"), ("MAC address", "dc:a6:32:4f:19:0b")]
WINTERLAND = replace(GD, date=(12, 31, 1978), venue="Winterland Arena, San Francisco, CA", tapes=6)
WINTERLAND_DAYS = {2, 12, 15, 16, 17, 19, 21, 22, 27, 28, 29, 30, 31}
TODAY = replace(GD, date=(12, 13, 1980), venue="Long Beach Arena, Long Beach, CA")
TODAY_DAYS = {1, 5, 6, 12, 13, 26, 27, 28, 30, 31}

# ---------------------------------------------------------------- the call behind each reference screen
# Each entry is called with no argument and returns the screen before panel conversion.

SCREENS = {
    "S01-boot-wifi": lambda: screens.boot(0.5),
    "S01b-boot-wifi-slow": lambda: screens.boot(1.4, status="Still looking for Wi-Fi", sub="Check that the router is on"),
    "S02-loading": lambda: screens.boot(2.1, status="Loading shows", sub="Almost there"),
    "S03-collecting": lambda: screens.collecting(ALL, 6, 0.8, 23412),
    "S03b-collecting-many": lambda: screens.collecting(MANY, 12, 0.8, 48210),
    "S03c-collecting-many-start": lambda: screens.collecting(MANY, 0, 0.8, 1203),
    "S04a-dial-first-run": lambda: screens.dial(GD, MAY77, GD_YEARS, hint=True),
    "S04b-dial": lambda: screens.dial(GD, MAY77, GD_YEARS, hot=1),
    "S04b2-dial-rolling": lambda: screens.dial(
        replace(GD, date=(5, 9, 1977)), MAY77, GD_YEARS, hot=1, settled=False, roll=("8", 0.5, 1)),
    "S04c-dial-noshow": lambda: screens.dial(replace(GD, date=(5, 6, 1977)), MAY77, GD_YEARS),
    "S04d-dial-noyear": lambda: screens.dial(replace(GD, date=(5, 6, 1975)), set(), GD_YEARS, hot=2),
    "S04e-dial-while-playing": lambda: screens.dial(
        WINTERLAND, WINTERLAND_DAYS, GD_YEARS, now_playing=replace(GD, frac=.42)),
    "S04f-dial-today": lambda: screens.dial(TODAY, TODAY_DAYS, GD_YEARS, top_left="TODAY IN HISTORY"),
    "S15-dial-year-range": lambda: screens.dial(replace(GD, year_text="1977–79"), MAY77, GD_YEARS),
    "S04g-dial-all-bands": lambda: screens.dial(replace(GD, bands=1), MAY77, GD_YEARS, combined=ALL_BANDS_YEARS),
    "S04h-dial-two-bands": lambda: screens.dial(replace(GD, bands=2), MAY77, GD_YEARS, combined=ALL_BANDS_YEARS),
    "S05-travel": lambda: screens.travel(GD, 0.9, 1991),
    "S09-travel-random": lambda: screens.travel(KG, 0.6, 2017, chip_text="RANDOM SHOW"),
    "S06a-playing": lambda: screens.playing(GD, 0.4),
    "S06b-playing-sonos": lambda: screens.playing(KG, 1.2),
    "S06c-playing-generic": lambda: screens.playing(PH, 2.6),
    "S06d-playing-noband": lambda: screens.playing(OSEES, 0.9),
    "S06e-seek": lambda: screens.playing(KG, 1.2, seek=(30, 761, 1082)),
    "S06f-offline": lambda: screens.playing(replace(WSP, offline=True), 0.3),
    "S06g-hold": lambda: screens.hold_bar(screens.playing(GD, 0.4), "HOLD: RANDOM SHOW", 0.6),
    "S07a-paused": lambda: screens.playing(KG, 1.2, state="pause"),
    "S07b-stopped": lambda: screens.playing(GD, 0.4, state="stop"),
    "S07c-ended": lambda: screens.playing(PH, 2.6, state="ended"),
    "S20a-ambient": lambda: screens.ambient(GD, 4.0),
    "S20b-ambient-title": lambda: screens.ambient(
        replace(GD, n=13, track="Morning Dew", frac=.02), 6.0, sc=screens.scene_for(replace(GD, n=13), step=1), title=1.0),
    "S20c-ambient-gizz": lambda: screens.ambient(KG, 5.0, sc=screens.scene_for(KG, step=1)),
    "S08-tape-list": lambda: screens.tape_list(TAPES, 2, GD_ACC, playing_index=0),
    "S08b-tape-list-stars": lambda: screens.tape_list(TAPES[:4], 1, GD_ACC, rows=TAPE_ROWS),
    "S08c-tape-list-stars-5sel": lambda: screens.tape_list(TAPES[:4], 0, GD_ACC, rows=TAPE_ROWS),
    "S08d-tape-list-stars-0sel": lambda: screens.tape_list(TAPES[:4], 2, GD_ACC, rows=TAPE_ROWS),
    "S10a-menu": lambda: screens.main_menu(MAIN_ROWS, 0, GD_ACC),
    "S10b-menu-scrolled": lambda: screens.main_menu(MAIN_ROWS, 3, GD_ACC),
    "S10c-menu-end": lambda: screens.main_menu(MAIN_ROWS, 13, GD_ACC),
    "S22a-this-day": lambda: screens.main_menu(THIS_DAY_ROWS, 0, GD_ACC, "This day"),
    "S22b-this-day-scrolled": lambda: screens.main_menu(THIS_DAY_ROWS, 4, GD_ACC, "This day"),
    "S23a-volume": lambda: screens.volume(80, GD_ACC),
    "S23b-volume-zero": lambda: screens.volume(0, GD_ACC),
    "S24a-band-pick": lambda: screens.main_menu(BAND_PICK_ROWS, 0, band("GratefulDead")[1], "Bands"),
    "S11a-artist": lambda: screens.list_menu("Artist", ARTISTS, 1, GD_ACC, current="Grateful Dead"),
    "S11b-artist-scrolled": lambda: screens.list_menu("Artist", ARTISTS, 7, GD_ACC, current="Grateful Dead"),
    "S11c-switching": lambda: screens.switching("KingGizzardAndTheLizardWizard", 0.7),
    "S12-info": lambda: screens.info(INFO_PAIRS),
    "S16a-speaker-searching": lambda: screens.list_menu("Speaker", SPEAKERS_SEARCH, 1, GD_ACC, current="This box", rot=1),
    "S16b-speaker": lambda: screens.list_menu("Speaker", SPEAKERS, 3, GD_ACC, current="Living Room"),
    "S16c-speaker-none": lambda: screens.list_menu("Speaker", SPEAKERS_NONE, 2, GD_ACC, current="This box"),
    "S16d-speaker-set": lambda: screens.notice(
        "Speaker changed", "Living Room + Kitchen", "The music plays there now.", color=GD_ACC),
    "S17-sonos-missing": lambda: screens.notice("Sonos", "Can't find Living Room", "Playing on this box instead."),
    "S18-fetch-failed": lambda: screens.notice("Couldn't play", "This show didn't load", "SELECT tries again \u00b7 STOP goes back"),
    "S19-no-wifi": lambda: screens.notice(
        "No Wi-Fi", "Lost the connection", "Trying again. Music resumes on its own."),
    "S13a-confirm-shutdown": lambda: screens.confirm("Shut down", "Shut down?", "The music will stop.", "Shut down", 0, GD_ACC),
    "S13b-confirm-restart": lambda: screens.confirm("Restart", "Restart?", "Back in about a minute.", "Restart", 1, GD_ACC),
    "S13c-shutting-down": lambda: screens.boot(
        0.2, title=("SEE YOU", "SOON"), status="Shutting down", sub="Unplug when it goes dark"),
    "S13d-restarting": lambda: screens.boot(
        0.9, title=("BE RIGHT", "BACK"), status="Restarting", sub="Back in about a minute"),
    "S13e-confirm-wifi": lambda: screens.confirm(
        "Wi-Fi", "Set up Wi-Fi?", "Music stops while you set up Wi-Fi", "Set up", 0, GD_ACC),
    "S21a-setup-qr": lambda: screens.setup_qr(SETUP_MATRIX),
    "S21b-setup-text": lambda: screens.setup_text(SETUP_SSID),
    "S21c-setup-qr-menu": lambda: screens.setup_qr(SETUP_MATRIX, "Press Stop to go back"),
    "S21d-setup-phone": lambda: screens.boot(0.6, SETUP_TITLE, "Pick your Wi-Fi", "on the phone"),
    "S21e-setup-joining": lambda: screens.boot(1.1, SETUP_TITLE, "Joining HomeNet", "About 30 seconds"),
    "S21f-setup-joined": lambda: screens.boot(1.6, SETUP_TITLE, "Joined HomeNet", ""),
    "S21g-setup-failed": lambda: screens.notice("Wi-Fi", "Couldn't join HomeNet", "Check the password on your phone"),
    "S21h-setup-refused": lambda: screens.notice("Wi-Fi", "Couldn't start Wi-Fi setup", "Run install_service.sh once"),
    "S21i-setup-leaving": lambda: screens.boot(0.3, SETUP_TITLE, "Reconnecting", "About 30 seconds"),
    "S21j-setup-trying": lambda: screens.boot(2.4, SETUP_TITLE, "Trying saved Wi-Fi", "About 30 seconds"),
    "S21k-setup-cable": lambda: screens.notice(
        "Wi-Fi", "Couldn't start Wi-Fi setup", "Unplug the network cable first"),
}

# ---------------------------------------------------------------- the frames behind each strip

FPS = 20
TURN = 36  # frames of one turn of the record at 20 fps


def _with_overrides(overrides, draw):
    """`draw()` with these band overrides in force; the ones set before come back, also when it raises."""
    before = theme.overrides()
    theme.set_overrides(overrides)
    try:
        return draw()
    finally:
        theme.set_overrides(before)


SCREENS.update({
    "S25a-playing-heart": lambda: _with_overrides(KG_FULL_NAME, lambda: screens.playing(replace(KG, fav=True), 1.2)),
    "S25b-dial-heart": lambda: screens.dial(LONG_BAND, MAY77, LONG_BAND_YEARS),
    "S25c-dial-heart-tapes": lambda: screens.dial(WSP_DIAL, {3, 4, 17, 18, 19}, WSP_YEARS),
    "S25d-favorites": lambda: screens.main_menu(FAV_ROWS, 2, GD_ACC, "Favorites", current=3),
    "S25e-favorites-status": lambda: screens.main_menu(FAV_STATUS_ROWS, 2, GD_ACC, "Favorites"),
    "S25f-favorites-empty": lambda: screens.main_menu(FAV_EMPTY_ROWS, 0, GD_ACC, "Favorites"),
    "S25g-favorite-added": lambda: screens.notice(
        "Favorites", "Favorite added", "Copying an audience tape for offline.", color=GD_ACC),
    "S25h-favorite-remove": lambda: screens.confirm(
        "Favorites", "Remove it?", "Deletes the copy on this box.", "Remove", 0, GD_ACC),
})


def step():
    """The turn of the record per frame, looked up when called."""
    return screens.SPIN / FPS


def _rolled(prev, new, hot, days, n=3):
    """Frames of one detent: the hot reel rolls from `prev` to `new` over n frames."""
    m, d, y = prev.date
    old = [MON[m - 1], str(d), str(y)][hot]
    direction = 1 if new.date[::-1] > prev.date[::-1] else -1
    return [screens.dial(new, days, GD_YEARS, hot=hot, settled=False, roll=(old, (i + 1) / n, direction))
            for i in range(n)]


def _trip(s):
    """Select, travel, landing: 34 travel frames then 16 landing frames."""
    sc = screens.scene_for(s, name="tunnel")
    years = screens.travel_years(2026, s.date[2], 20)
    frames = [screens.travel(s, i / FPS, years[min(i, 19)], sc=sc) for i in range(34)]
    for i in range(16):
        frames.append(screens.landing(s, i, (i + 1) * step(), frames[33]))
    return frames


def _opening():
    home = screens.scene_for(GD)
    return [screens.opening(GD, i, 0.0, sc=home) for i in range(22)]


def _closing():
    last = screens.ambient(GD, 3.0)
    return [screens.closing(GD, i, i * step(), last) for i in range(12)]


# name: (the frames before panel conversion, the crop box x, y, w, h or None for the whole frame)
STRIPS = {
    "A1-record-spin": (lambda: [screens.playing(GD, i * step()) for i in range(TURN)], (84, 0, 76, 66)),
    "A2-travel": (lambda: _trip(GD)[:34:2], None),
    "A3-landing": (lambda: _trip(GD)[34:], None),
    "A12-reel-roll": (lambda: _rolled(replace(GD, date=(5, 7, 1977)), GD, 1, MAY77), (60, 17, 31, 36)),
    "A13-opening": (_opening, None),
    "A14-closing": (_closing, None),
}


# ---------------------------------------------------------------- rendering


def render_screen(name):
    """The panel-converted picture of one reference screen."""
    return viz.to_panel(SCREENS[name]())


def strip_frames(name):
    """The frames of one strip: dithered at full size, then cropped."""
    frames, box = STRIPS[name]
    out = []
    for frame in frames():
        panel = viz.to_panel(frame)
        out.append(panel.crop((box[0], box[1], box[0] + box[2], box[1] + box[3])) if box else panel)
    return out


def stack(frames):
    """Frames one under the other, as the strip files are."""
    strip = Image.new("RGB", (frames[0].width, frames[0].height * len(frames)))
    for i, frame in enumerate(frames):
        strip.paste(frame, (0, i * frame.height))
    return strip


def render_strip(name):
    """The panel-converted strip picture of one reference strip."""
    return stack(strip_frames(name))
