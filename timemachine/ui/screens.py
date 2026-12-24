"""Every screen of the redesigned UI as a pure function: the same arguments give the same 160x128 picture.

Screens return an RGB image before panel conversion; the caller runs `viz.to_panel` on the finished frame.
Nothing here reads the archive, the player or the clock, and nothing is kept between calls except the picture
cache of `records` and the font cache of `theme`. Time and rotation are arguments.

The pictures are checked against the reference PNGs of the design in test/reference/ui/. See docs/UI.md.
"""
import math
from dataclasses import dataclass, field

import numpy as np
from PIL import Image, ImageDraw

from timemachine.ui import viz
from timemachine.ui.records import REC_C, REC_R, art, mini_record, neutral_art, record, zoomed_record
from timemachine.ui.text import chip, clean_track, fit, label, one_line, shrink, tape_row, wrap
from timemachine.ui.theme import (
    AMBER,
    BLACK,
    DISPLAY,
    FAINT,
    INK,
    LABEL,
    MON,
    MUTE,
    NEUTRAL,
    OFF,
    TEXT,
    band,
    fmt_date,
    show_colors,
    year_range,
)

W, H = viz.W, viz.H

SPIN_BOX = (84, 0, 76, 66)  # x, y, w, h that changes on each spin frame
PANEL_Y = 66  # top of the black text panel
SPIN = 2 * math.pi * (100 / 3) / 60  # 33 1/3 rpm in radians per second
HEART = (".##.##.", "#######", "#######", "#######", ".#####.", "..###..", "...#...")  # 7x7 px
HEART_GAP = 3  # px between the band's name and the heart, and of black past it where the name is backed
HEART_ROOM = HEART_GAP + len(HEART[0])  # px the name gives up to the heart
SLOTS = [(3, 52), (60, 31), (96, 61)]  # x, width of the month, day and year reels
REEL_Y, REEL_H = 17, 36  # reels clip to y 17..52


@dataclass(frozen=True)
class ShowView:
    """What a screen needs to know about a show; the app fills it, a screen never reads the archive."""

    collection: str  # archive.org collection
    date: tuple  # (month, day, year)
    venue: str | None = ""  # empty shows "Venue unknown"
    track: str | None = ""  # raw title; the screens clean it
    n: int = 1  # 1-based position of the track
    N: int = 1  # tracks in the show
    frac: float | None = 0.0  # progress through the track, 0 to 1
    sbd: bool = False
    flac: bool = False
    room: str | None = ""  # Sonos room; empty for the box's own jack
    offline: bool = False
    tapes: int | None = 1  # tapes of this date; over 1 is shown on the Dial
    year_text: str | None = None  # a year range such as "1977–79", in place of the year
    # Out of comparisons: two views that differ only here are the same picture, so neither is worth a post
    kind: str = field(default="", compare=False)  # the recording's kind as `showdata` names it; "" when unknown
    saved: bool = field(default=False, compare=False)  # the sound is read from the card
    mtx: bool = False
    bands: int = 1  # bands with a show on this date; 2 or more is shown on the Dial in place of the tape count
    fav: bool = False  # the show is a favorite: a heart follows the band's name


@dataclass(frozen=True)
class RowView:
    """One row of a menu. `value` is the second line of `main_menu`; `collection`, `palette` and `scene` draw a mini
    record in `list_menu`."""

    text: str
    value: str | None = ""  # second line; main_menu only
    # "item", "back", "muted", "searching" or "favorite"; "back" is drawn as "item", and so is "favorite", but
    # main_menu shrinks its value by one size when only that makes it fit
    kind: str = "item"
    collection: str | None = None  # draws this band's mini record; list_menu only
    palette: tuple | None = None  # for that mini record
    scene: str | None = None  # for that mini record
    stars: float | None = None  # main_menu: 0 to 5 in halves draws 5 stars before the value; None draws none
    reviews: int = 0  # main_menu: the count shown beside the stars


# ---------------------------------------------------------------- shared pieces


def _status_icon(d, state, acc):
    if state == "play":
        d.polygon([(5, 112), (5, 122), (12, 117)], fill=acc)
    elif state == "pause":
        d.rectangle((5, 112, 7, 122), fill=AMBER)
        d.rectangle((10, 112, 12, 122), fill=AMBER)
    else:
        d.rectangle((5, 113, 13, 121), fill=MUTE)


def _unit(v):
    """A fraction limited to 0..1; a missing or unreadable one counts as 0."""
    try:
        v = float(v)
    except (TypeError, ValueError):
        return 0.0
    return min(1.0, max(0.0, v)) if v == v else 0.0


def _seconds(v):
    """Whole seconds, rounded down; 0 for a negative or unreadable value."""
    try:
        return max(0, int(v))
    except (TypeError, ValueError, OverflowError):
        return 0


def _put(d, xy, t, font, fill, w=None, anchor=None):
    """Draw caller text as one line, cut with an ellipsis to w pixels when w is given."""
    kw = {} if anchor is None else {"anchor": anchor}
    d.text(xy, fit(d, t, font, w) if w is not None else one_line(t), font=font, fill=fill, **kw)


def _progress(d, frac, acc, thick=False, track=OFF):
    frac = _unit(frac)
    y = 123 if thick else 125
    d.rectangle((0, y, W - 1, 127), fill=track)
    if frac > 0:
        d.rectangle((0, y, max(0, int(W * frac) - 1), 127), fill=acc)


def _show_art(s):
    return art(s.collection, s.date)


def _band_name(d, name, room, acc, fav, backed=False):
    """The band's name on the top row, cut to `room` px, with the heart of a favorite inside that room."""
    shown = fit(d, name.upper(), LABEL(), room - (HEART_ROOM if fav else 0))
    label(d, (5, 1), shown, acc, backed=backed)
    if not fav:
        return
    x = 5 + int(d.textlength(shown, font=LABEL())) + HEART_GAP  # rounded down, so the heart stays inside `room`
    if backed:  # the name's black box, carried on under the heart
        bottom = d.textbbox((5, 1), shown, font=LABEL())[3] + 2
        d.rectangle((x, 0, x + len(HEART[0]) - 1 + HEART_GAP, bottom), fill=BLACK)
    d.point([(x + i, 5 + j) for j, line in enumerate(HEART) for i, c in enumerate(line) if c == "#"], fill=acc)


def hold_bar(im, text, frac):
    """S06g Holding PLAY: the hold bar over a finished screen, on a copy. Reference: S06g-hold."""
    im = im.copy()
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, W - 1, 16), fill=BLACK)
    label(d, (5, 1), fit(d, text, LABEL(), W - 10), AMBER)
    d.rectangle((0, 14, W - 1, 16), fill=OFF)
    d.rectangle((0, 14, int((W - 1) * _unit(frac)), 16), fill=AMBER)
    return im


# ================================================================= S06/S07 Playing


def _offline_width(d):
    return int(d.textlength("OFFLINE", font=LABEL())) + 5


def _tags(s):
    """The chips of a show, in drawing order: the kind of source first, then the file format."""
    return [t for t, on in (("SBD", s.sbd), ("MTX", s.mtx), ("FLAC", s.flac)) if on]


def _tags_before_offline(d, x, tags, offline):
    """The tags that stay left of the OFFLINE chip (`offline` px wide, 0 when not shown), so that it ends by x 155:
    FLAC goes first, then MTX, then SBD.

    Being offline is what the listener must see, and the kind of source says more than the file format.
    """
    tags = list(tags)
    while tags and x + sum(int(d.textlength(t, font=LABEL())) + 10 for t in tags) + offline > 155:
        tags.remove(next(t for t in ("FLAC", "MTX", "SBD") if t in tags))
    return tags


def playing_ui(s, state="play", seek=None):
    """S06 Playing and S07 Paused, Stopped, End of show: everything but the record, as an RGBA layer.

    Seen through `playing`: S06a-playing, S06b-playing-sonos, S06c-playing-generic, S06d-playing-noband,
    S06e-seek, S06f-offline, S07a-paused, S07b-stopped, S07c-ended, S25a-playing-heart.
    """
    name, acc, _ = band(s.collection)
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    m, dd, y = s.date
    _band_name(d, name, W - 10, acc, s.fav, backed=True)
    d.text((4, 34), f"{MON[m - 1]} {dd}", font=DISPLAY(23), fill=INK, anchor="ls")
    d.text((4, 64), str(y), font=DISPLAY(40), fill=INK, anchor="ls")
    d.rectangle((0, PANEL_Y, W, H), fill=BLACK)
    _put(d, (5, 66), one_line(s.venue) or "Venue unknown", TEXT(12, "Medium"), MUTE, W - 10)
    if state == "stop":
        lines, sub = ["Stopped"], "Press PLAY to start over"
    elif state == "ended":
        lines, sub = ["End of show"], "PLAY to hear it again"
    else:
        lines, sub = wrap(d, clean_track(s.track, s.n), TEXT(14), W - 10, 2), None
    for i, line in enumerate(lines):
        d.text((5, 80 + i * 15), line, font=TEXT(14), fill=INK)
    if sub:
        d.text((5, 95), sub, font=TEXT(12, "Medium"), fill=MUTE)
    _status_icon(d, "stop" if state in ("stop", "ended") else state, acc)
    if seek:
        delta, pos, dur = seek
        dur = _seconds(dur)
        pos = min(_seconds(pos), dur)  # a position outside the track is held at its ends
        try:
            delta = int(delta)
        except (TypeError, ValueError, OverflowError):
            delta = 0  # a missing or unreadable jump reads as +0s
        x = chip(d, 17, 110, f"{'+' if delta >= 0 else '–'}{abs(delta)}s", AMBER)
        times = f"{pos // 60}:{pos % 60:02d} / {dur // 60}:{dur % 60:02d}"
        _put(d, (x - 2, 110), times, LABEL(), INK, 155 - (x - 2))  # a huge length must not run off the picture
        _progress(d, pos / dur if dur else 0, acc, thick=True)
    else:
        # The counter is the last thing cut: it leaves the OFFLINE chip (when shown) room to end by x 155.
        count = fit(d, f"{s.n}/{s.N}", LABEL(), 155 - 17 - 6 - (_offline_width(d) if s.offline else 0))
        d.text((17, 110), count, font=LABEL(), fill=INK)
        x = 17 + int(d.textlength(count, font=LABEL())) + 6
        tags = _tags_before_offline(d, x, _tags(s), _offline_width(d) if s.offline else 0)
        for tag in tags:
            x = chip(d, x, 110, tag, acc)
        room = one_line(s.room)
        if s.offline:
            x = chip(d, x, 110, "OFFLINE", AMBER)
        elif room:
            rf = LABEL() if d.textlength(room, font=LABEL()) <= W - 7 - x else TEXT(10, "Bold")
            _put(d, (W - 5, 111 if rf.size == 10 else 110), room, rf, MUTE, W - 7 - x, anchor="ra")
        if state in ("play", "pause"):
            _progress(d, s.frac, acc)
    return ov


def playing(s, rot=0.0, state="play", seek=None, ui=1.0, k=0.0):
    """S06 Playing and S07 Paused, Stopped, End of show. state: play | pause | stop | ended.

    seek: None or (delta_s, pos_s, dur_s). ui: opacity of the text layer. k: how far the record has opened.
    References: S06a-playing, S06b-playing-sonos, S06c-playing-generic, S06d-playing-noband, S06e-seek,
    S06f-offline, S07a-paused, S07b-stopped, S07c-ended; strip A1-record-spin.
    """
    acc = band(s.collection)[1]
    if k > 0:
        im = zoomed_record(_show_art(s), rot, k, acc)
    else:
        im = Image.new("RGB", (W, H), BLACK)
        rc = record(_show_art(s), REC_R, rot, ring=acc)
        if state in ("stop", "ended"):
            rc = Image.merge("RGBA", [*[c.point(lambda v: int(v * 0.45)) for c in rc.split()[:3]], rc.getchannel("A")])
        im.paste(rc, (REC_C[0] - REC_R, REC_C[1] - REC_R), rc)
    if ui <= 0:
        return im
    ov = playing_ui(s, state, seek)
    if ui < 1:
        ov.putalpha(ov.getchannel("A").point(lambda v: int(v * ui)))
    im.paste(ov, (0, 0), ov)
    return im


# ================================================================= Ambient


def scene_for(s, step=0, name=None):
    """A new live scene for a show, on every call. step 0 is the show's home scene (the one on its record).

    Each track change while ambient moves one step along the show's list. Nothing is kept: the scene
    `trails` builds on its earlier frames, so the caller makes a scene once when a screen starts, keeps it
    while that screen is shown, and passes it as `sc` to `travel`, `opening` and `ambient`.
    """
    names = viz.show_scenes(s.collection, s.date)
    named = bool(name)
    name = name or names[step % len(names)]
    track = s.n if step else 0  # step 0 matches the record art exactly
    # Travel asks for the tunnel by name at step 0 and keeps the band's own colors.
    colors = band(s.collection)[2] if named and not step else show_colors(s.collection, s.date)
    return viz.make_scene(name, s.collection, s.date, colors, track)


def scene_frame(sc, t, overlay=None):
    """One full-screen frame of a scene as an RGB image (undithered; `viz.to_panel` dithers at the end).

    An `overlay` (the band's art) lays its stencil into the index image before the palette lookup and pastes its
    sprites on the finished picture after the fog.
    """
    idx = sc.frame(t)
    if overlay is not None:
        idx = overlay.index(idx, t)
    im = Image.fromarray(np.clip(viz.fog(sc, viz.smooth_rgb(sc, idx)), 0, 255).astype(np.uint8))
    return im if overlay is None else overlay.paint(im, t)


def ambient(s, t, sc=None, title=0.0, overlay=None):
    """S20 Ambient: full-screen art with a 3 px progress line; title is the 0..1 opacity of the caption.

    The `overlay` is withheld while the caption shows, so the track's name is never read over the band's art.

    References: S20a-ambient, S20b-ambient-title, S20c-ambient-gizz.
    """
    acc = band(s.collection)[1]
    sc = sc or scene_for(s)
    im = scene_frame(sc, t, overlay if title <= 0 else None)
    d = ImageDraw.Draw(im)
    if title > 0:
        cap = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        cd = ImageDraw.Draw(cap)
        lines = wrap(cd, clean_track(s.track, s.n), TEXT(14), W - 10, 2)
        top = 108 - 15 * len(lines)
        cd.rectangle((0, top - 16, W, 124), fill=BLACK)
        cd.text((5, top - 14), f"{s.n}/{s.N}", font=LABEL(), fill=acc)
        m, dd, y = s.date
        cd.text((W - 5, top - 14), fmt_date(m, dd, y), font=LABEL(), fill=MUTE, anchor="ra")
        for i, line in enumerate(lines):
            cd.text((5, top + 1 + i * 15), line, font=TEXT(14), fill=INK)
        cap.putalpha(cap.getchannel("A").point(lambda v: int(v * title)))
        im.paste(cap, (0, 0), cap)
    _progress(d, s.frac, acc, track=BLACK)
    return im


# ================================================================= S04 Dial


def _reel(text, color, old=None, p=1.0, direction=1, w=52, align="m"):
    """One reel of the date. p < 1: `old` is rolling out and `text` rolling in.

    direction +1: the new value comes up from below (knob turned forward).
    """
    tile = Image.new("RGB", (w, REEL_H), BLACK)
    d = ImageDraw.Draw(tile)
    x = {"l": 0, "m": w / 2, "r": w}[align]
    off = round((1 - p) * REEL_H) * direction
    _put(d, (x, 33 + off), text, DISPLAY(42), color, w, anchor=align + "s")
    if old is not None and p < 1:
        _put(d, (x, 33 + off - REEL_H * direction), old, DISPLAY(42), color, w, anchor=align + "s")
    return tile


def _year_span(collection, counts, y, combined=False):
    """First and last year of the years footer. It depends on the counts only, so it stays still while the knobs turn.

    One band: its table range, widened at either end only to a year with a recording on the box. A range still open
    (no last year) ends at the latest recorded year. Several bands: the recorded years.
    """
    recorded = sorted(k for k, v in counts.items() if v > 0)
    if combined:
        return (recorded[0], recorded[-1]) if recorded else (y, y)
    span = year_range(collection)
    if span is None:
        return (recorded[0], recorded[-1]) if recorded else (y, y)
    first, last = span
    if last is None:
        last = recorded[-1] if recorded else first
    if recorded:
        first, last = min(first, recorded[0]), max(last, recorded[-1])
    return first, last


def _year_marker(d, x0, x1):
    """Amber triangle above the chosen year's bar: rows 105-107, 7, 5 and 3 px wide, centred on the bar (left of
    centre on an even width), kept clear of the screen edges. Rows 108 and 109 stay empty."""
    cx = min(max((x0 + x1) // 2, 3), W - 4)
    for row, half in ((105, 3), (106, 2), (107, 1)):
        d.line((cx - half, row, cx + half, row), fill=AMBER)


def dial(s, show_days, year_counts, hot=None, settled=True, now_playing=None, footer="auto",
         top_left=None, hint=False, flash_off=False, roll=None, combined=None):
    """S04 Dial, with S15 the year range on it. The three date reels, the day dots and the footer.

    show_days: set of days of this month with shows. year_counts: {year: n}. hot: 0/1/2 = part being turned
    (amber). now_playing: the playing `ShowView` or None. footer: 'years' | 'now' | 'auto' (years unless
    something is playing). roll: None or (old_text, progress 0..1, direction +1/-1) for the hot reel.
    combined: None, or {year: shows} over every loaded band; the years footer then spans those years for every date
    and draws its bars neutral, so it stays put while the knobs turn. The footer's bars are dimmed to 45%; the chosen year is
    full amber with a small triangle above it.
    References: S04a-dial-first-run, S04b-dial, S04b2-dial-rolling, S04c-dial-noshow, S04d-dial-noyear,
    S04e-dial-while-playing, S04f-dial-today, S04g-dial-all-bands, S04h-dial-two-bands, S15-dial-year-range,
    S25b-dial-heart, S25c-dial-heart-tapes; strip A12-reel-roll.
    """
    name, acc, _ = band(s.collection)
    show_days, year_counts = show_days or (), year_counts or {}
    im = Image.new("RGB", (W, H), BLACK)
    d = ImageDraw.Draw(im)
    m, dd, y = s.date
    has = dd in show_days
    tapes = f"{s.tapes} TAPES" if not top_left and settled and has and (s.tapes or 1) > 1 else ""
    if not top_left and settled and has and s.bands >= 2:
        tapes = f"{s.bands} BANDS"
    if top_left:
        label(d, (5, 1), fit(d, top_left, LABEL(), W - 10), AMBER)
    else:
        # The tape count is on the same row: the title leaves it 6 px of clear space.
        room = W - 10 - (d.textlength(tapes, font=LABEL()) + 6 if tapes else 0)
        # Like the count, the heart is of the date at rest: not of one the knobs are rolling past.
        _band_name(d, name, room, acc, s.fav and settled and has)
    if tapes:
        label(d, (W - 5, 1), tapes, MUTE, "ra")
    # An empty range text is no range text: the year stays.
    parts = [MON[m - 1], str(dd), one_line(s.year_text) or str(y)]
    if d.textlength(parts[2], font=DISPLAY(42)) <= SLOTS[2][1]:
        for i, (p, (sx, sw)) in enumerate(zip(parts, SLOTS)):
            r = roll if (roll and hot == i) else (None, 1.0, 1)
            im.paste(_reel(p, AMBER if hot == i else INK, r[0], r[1], r[2], sw, "rml"[i]), (sx, REEL_Y))
    else:  # a year range: one centered line, shrunk to fit, no rolling
        for size in (40, 36, 32):
            f = DISPLAY(size)
            gap = round(9 * size / 48)
            tw = sum(d.textlength(p, font=f) for p in parts) + 2 * gap
            if tw <= W - 6:
                break
        else:  # even the smallest size is too wide: the range text is cut
            parts[2] = fit(d, parts[2], f, W - 6 - 2 * gap - sum(d.textlength(p, font=f) for p in parts[:2]))
            tw = sum(d.textlength(p, font=f) for p in parts) + 2 * gap
        x = (W - tw) / 2
        for i, p in enumerate(parts):
            d.text((x, 50), p, font=f, fill=AMBER if hot == i else INK, anchor="ls")
            x += d.textlength(p, font=f) + gap
    if hint:
        for (sx, sw), t in zip(SLOTS, ("MONTH", "DAY", "YEAR")):
            label(d, (sx + sw / 2, 54), t, AMBER, "ma")
        d.text((5, 70), "then press SELECT to play", font=TEXT(12, "Medium"), fill=INK)
    elif settled:
        if has:
            for i, line in enumerate(wrap(d, one_line(s.venue) or "Venue unknown", TEXT(13), W - 10, 2)):
                d.text((5, 57 + i * 15), line, font=TEXT(13), fill=INK)
        elif not year_counts.get(y):
            d.text((5, 57), f"No shows in {y}", font=TEXT(13), fill=MUTE)
            d.text((5, 72), "Turn YEAR for more", font=TEXT(13), fill=AMBER)
        else:
            d.text((5, 57), "No show this date", font=TEXT(13), fill=MUTE)
            if not flash_off:
                d.text((5, 72), "Press DAY for the next", font=TEXT(13), fill=AMBER)
    mdays = [31, 29 if y % 4 == 0 else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][m - 1]
    for i in range(1, mdays + 1):
        x = 3 + (i - 1) * 5
        on = i in show_days
        if i == dd:
            d.rectangle((x - 1, 91, x + 3, 98), fill=AMBER if on else BLACK, outline=AMBER)
        else:
            d.rectangle((x, 94, x + 2, 96), fill=acc if on else OFF)
    if footer == "auto":
        footer = "now" if now_playing else "years"
    if footer == "now" and not now_playing:
        footer = "years"
    if footer == "years":
        counts, bar = year_counts, acc
        if combined:
            counts, bar = combined, NEUTRAL[1]
        y0, y1 = _year_span(s.collection, counts, y, combined=bool(combined))
        bar = tuple(int(c * 0.45) for c in bar)
        n = y1 - y0 + 1
        mx = max(counts.values(), default=0) or 1
        gap = 2 if 150 // n >= 4 else 1  # a gap only while every bar stays 3 px or wider
        for i in range(n):
            v = counts.get(y0 + i, 0)
            x0 = 5 + int(i * 150 / n)
            x1 = max(x0, 5 + int((i + 1) * 150 / n) - gap)
            h = max(1, round(15 * v / mx)) if v > 0 else 1
            if y0 + i == y:
                d.rectangle((x0, 125 - max(3, h), x1, 124), fill=AMBER)
                _year_marker(d, x0, x1)
            else:
                d.rectangle((x0, 125 - h, x1, 124), fill=bar if v > 0 else OFF)
    else:
        p = now_playing
        pm, pd, py = p.date
        pacc = band(p.collection)[1]
        d.polygon([(5, 107), (5, 117), (12, 112)], fill=pacc)
        t = fmt_date(pm, pd, py)
        d.text((17, 105), t, font=LABEL(), fill=INK)
        tx = 17 + d.textlength(t, font=LABEL()) + 6
        track = fit(d, clean_track(p.track, p.n), TEXT(11, "Medium"), W - 5 - tx)
        d.text((tx, 105), track, font=TEXT(11, "Medium"), fill=MUTE)
        _progress(d, p.frac, pacc)
    return im


# ================================================================= S05/S09 Travel and landing


def travel(s, t, year_shown, chip_text=None, sc=None):
    """S05 Fetching the show, S09 Random show: the show's colors as a tunnel, the year counting back.

    t: seconds since Select. sc: the tunnel scene, made once by the caller (see `scene_for`).
    References: S05-travel, S09-travel-random; strip A2-travel.
    """
    acc = band(s.collection)[1]
    im = scene_frame(sc or scene_for(s, name="tunnel"), t)
    d = ImageDraw.Draw(im)
    tx = fit(d, str(year_shown), DISPLAY(58), 140)
    w = d.textlength(tx, font=DISPLAY(58))
    d.rounded_rectangle((W / 2 - w / 2 - 9, 30, W / 2 + w / 2 + 9, 88), 8, fill=BLACK)
    d.text((W / 2, 59), tx, font=DISPLAY(58), fill=INK, anchor="mm")
    m, dd, _ = s.date
    f = TEXT(13, "Bold")
    tx = fit(d, one_line(chip_text) or f"{MON[m - 1]} {dd}", f, 140)
    w = d.textlength(tx, font=f)
    d.rounded_rectangle((W / 2 - w / 2 - 7, 96, W / 2 + w / 2 + 7, 114), 5, fill=BLACK)
    d.text((W / 2, 105), tx, font=f, fill=acc, anchor="mm")
    return im


def travel_years(from_year, to_year, frames=20):
    """The year shown on each travel frame: an eased count from `from_year` to `to_year`, `frames` values.

    The last value is the target; holding it afterwards is the caller's job: years[min(i, frames - 1)].
    """
    out = []
    for i in range(frames):
        t = (i + 1) / frames
        t = 1 - (1 - t) ** 3
        out.append(round(from_year + (to_year - from_year) * t))
    return out


def landing(s, i, rot, last_travel):
    """Select to Playing at 20 fps. Frames 0-3: travel dissolves into the record art, full screen.

    4-11: the record shrinks into its corner. 12-15: the text fades in. Reference: strip A3-landing.
    """
    acc = band(s.collection)[1]
    i = max(0, min(i, 15))  # past the last frame the picture stays
    if i < 4:
        return Image.blend(last_travel, zoomed_record(_show_art(s), rot, 1.0, acc), (i + 1) / 4)
    if i < 12:
        return playing(s, rot, ui=0, k=1 - (i - 3) / 8)
    return playing(s, rot, ui=(i - 11) / 4)


def opening(s, i, rot, t=0.0, sc=None):
    """S20 Playing to Ambient at 20 fps. Frames 0-3: text fades. 4-13: record opens to full screen.

    14-21: dissolve into the live scene `sc`. Reference: strip A13-opening.
    """
    acc = band(s.collection)[1]
    i = max(0, min(i, 21))  # past the last frame the picture stays
    if i < 4:
        return playing(s, rot, ui=1 - (i + 1) / 4)
    if i < 14:
        return playing(s, rot, ui=0, k=(i - 3) / 10)
    return Image.blend(zoomed_record(_show_art(s), rot, 1.0, acc), ambient(s, t, sc), (i - 13) / 8)


def closing(s, i, rot, last_ambient):
    """S20 Ambient to Playing at 20 fps, on any button. Frames 0-2: dissolve to the record art.

    3-8: the record shrinks into its corner. 9-11: the text fades in. Reference: strip A14-closing.
    """
    acc = band(s.collection)[1]
    i = max(0, min(i, 11))  # past the last frame the picture stays
    if i < 3:
        return Image.blend(last_ambient, zoomed_record(_show_art(s), rot, 1.0, acc), (i + 1) / 3)
    if i < 9:
        return playing(s, rot, ui=0, k=1 - (i - 2) / 6)
    return playing(s, rot, ui=(i - 8) / 3)


# ================================================================= S01/S02 Boot, S11 switching, S03 collecting


def boot(rot, title=("TIME", "MACHINE"), status="Connecting to Wi-Fi", sub="This can take a minute",
         tex=None, ring=AMBER, title_color=INK):
    """S01 Starting up, S02 Loading, S13 Shutting down and Restarting, S21 Wi-Fi setup: a turning record and two
    lines of text.

    References: S01-boot-wifi, S01b-boot-wifi-slow, S02-loading, S13c-shutting-down, S13d-restarting,
    S21d-setup-phone, S21e-setup-joining, S21f-setup-joined, S21i-setup-leaving, S21j-setup-trying.
    """
    im = Image.new("RGB", (W, H), BLACK)
    rc = record(tex if tex is not None else neutral_art(), REC_R, rot, ring=ring)
    im.paste(rc, (REC_C[0] - REC_R, REC_C[1] - REC_R), rc)
    d = ImageDraw.Draw(im)
    for i, t in enumerate(title):
        f = DISPLAY(30)
        t = fit(d, t, f, 152)
        b = d.textbbox((4, 30 + 32 * i), t, font=f, anchor="ls")
        if b[2] > 84:
            d.rectangle((0, b[1] - 2, b[2] + 4, b[3] + 2), fill=BLACK)
        d.text((4, 30 + 32 * i), t, font=f, fill=title_color, anchor="ls")
    d.rectangle((0, PANEL_Y, W, H), fill=BLACK)
    # 155 px: one reference line is 152 wide.
    _put(d, (5, 72), status, TEXT(14), INK, 155)
    _put(d, (5, 90), sub, TEXT(12, "Medium"), MUTE, 155)
    return im


def switching(collection, rot):
    """S11 Switching bands: `boot` in the new band's colors, its name on two lines. Reference: S11c-switching."""
    name, acc, _ = band(collection)
    words = one_line(name).upper().split()
    lines = [" ".join(words[:-1]), words[-1]] if len(words) > 1 else [" ".join(words), ""]
    if len(lines[0]) > 11:
        lines = [words[0], " ".join(words[1:])]
    return boot(rot, title=lines, status="Switching bands", sub="Back in a few seconds",
                tex=art(collection), ring=acc, title_color=acc)


COLLECT_WINDOW = 7  # records in view once the row no longer fits
COLLECT_FROM = 9  # bands from which the row is a window that slides


def collecting_row(n, done):
    """(first band in view, pixels from one record to the next, bands in view) of a row of n bands, `done` loading.

    Up to 8 bands every one is in view, as the row has always been drawn. From 9 on, 7 are, and `done` stays the
    fourth from the left except near the ends of the row.
    """
    if n < COLLECT_FROM:
        return 0, (min(19, 150 // n) if n else 0), n
    return max(0, min(done - 3, n - COLLECT_WINDOW)), 19, COLLECT_WINDOW


def collecting(collections, done, rot, count, order=()):
    """S03 Collecting shows (first run). done: index of the band now loading; count: shows collected so far.
    order: the bands in the order the loader reaches them; band i is `order[i]` when there is one, else `collections[i]`.

    From 9 bands a window of 7 slides along the row; the bands out of view on either side are counted by `+N` on the
    "First time only" line, which is then centred.

    Reference: S03-collecting, S03b-collecting-many, S03c-collecting-many-start.
    """
    im = Image.new("RGB", (W, H), BLACK)
    d = ImageDraw.Draw(im)
    collections = list(collections or ())
    n = len(collections)
    collections = [order[i] if i < len(order) else c for i, c in enumerate(collections)]
    done = max(0, min(done, n - 1)) if n else 0
    counter = f"{done + 1}/{n}" if n else "0/0"
    label(d, (5, 1), fit(d, "COLLECTING SHOWS", LABEL(), W - 10 - d.textlength(counter, font=LABEL()) - 6), MUTE)
    label(d, (W - 5, 1), counter, MUTE, "ra")
    if count is not None:
        # The first size that fits 150 px; a count that cannot be read gives no number.
        try:
            shown = f"{int(count):,}"
        except (TypeError, ValueError, OverflowError):
            shown = ""
        # fit as well: a count too long even for the last size is cut, not drawn off the panel.
        _put(d, (4, 66), shown, shrink(d, shown, (54, 46, 38, 30), W - 10), INK, W - 10, anchor="ls")
    if n:
        _put(d, (5, 72), band(collections[done])[0], TEXT(14), INK, W - 10)
    first, step, seen = collecting_row(n, done)
    if n < COLLECT_FROM:
        d.text((5, 88), "First time only", font=TEXT(12, "Medium"), fill=MUTE)
    else:
        d.text((W // 2, 88), "First time only", font=TEXT(12, "Medium"), fill=MUTE, anchor="ma")
        if first:
            d.text((5, 88), f"+{first}", font=TEXT(12, "Medium"), fill=MUTE)
        if n - COLLECT_WINDOW - first > 0:
            d.text((W - 5, 88), f"+{n - COLLECT_WINDOW - first}", font=TEXT(12, "Medium"), fill=MUTE, anchor="ra")
    for slot in range(seen):
        i = first + slot
        cx, cy = 14 + slot * step, 114
        if i <= done:
            rc = mini_record(collections[i], rot if i == done else 0)
            im.paste(rc, (cx - 8, cy - 8), rc)
            if i == done:
                d.ellipse((cx - 11, cy - 11, cx + 10, cy + 10), outline=INK)
        else:
            d.ellipse((cx - 8, cy - 8, cx + 7, cy + 7), outline=FAINT)
    return im


# ================================================================= Menus


def _menu_frame(title, pos, total, room=None):
    """The black picture with the title and the `pos/total` counter. `room`: pixels for the title.

    By default the title takes what the counter leaves, less 6 px of clear space.
    """
    im = Image.new("RGB", (W, H), BLACK)
    d = ImageDraw.Draw(im)
    counter = f"{pos + 1 if total else 0}/{total}"
    if room is None:
        room = W - 10 - d.textlength(counter, font=LABEL()) - 6
    label(d, (5, 1), fit(d, one_line(title).upper(), LABEL(), room), MUTE)
    label(d, (W - 5, 1), counter, MUTE, "ra")
    return im, d


def _clamped(sel, rows):
    """The selected index held inside the rows."""
    return max(0, min(sel, len(rows) - 1))


def _scrollbar(d, top, visible, total, y0, y1):
    if total <= visible:
        return
    d.rectangle((W - 2, y0, W - 1, y1), fill=OFF)
    h = max(6, (y1 - y0) * visible // total)
    yy = y0 + (y1 - y0 - h) * top // max(1, total - visible)
    d.rectangle((W - 2, yy, W - 1, yy + h), fill=MUTE)


STAR_OUTER, STAR_INNER, STAR_PITCH = 4.5, 1.9, 10  # px: tip radius, notch radius, distance between star centres


def _star_points(cx, cy):
    """The ten corners of a five-pointed star with a tip straight up, tips and notches alternating."""
    return [
        (cx + r * math.cos(math.radians(-90 + 36 * i)), cy + r * math.sin(math.radians(-90 + 36 * i)))
        for i, r in ((i, STAR_OUTER if i % 2 == 0 else STAR_INNER) for i in range(10))
    ]


def _left_half(points, x):
    """The part of a polygon left of the vertical line `x` (Sutherland-Hodgman for one edge of the clip)."""
    out = []
    for i, (px, py) in enumerate(points):
        qx, qy = points[(i + 1) % len(points)]
        if px <= x:
            out.append((px, py))
        if (px <= x) != (qx <= x):
            t = (x - px) / (qx - px)
            out.append((x, py + t * (qy - py)))
    return out


def _stars(d, x, cy, value, fill):
    """Draw 5 stars from x: whole ones filled, a half one filled on its left, the rest outlines; returns the next x.

    There is no star glyph in the fonts, and the pictures are not antialiased: each star is one small polygon.
    """
    try:
        value = float(value)
    except (TypeError, ValueError, OverflowError):
        value = 0.0
    value = min(5.0, max(0.0, value)) if math.isfinite(value) else 0.0
    whole, half = int(value), value - int(value) >= 0.5
    for i in range(5):
        cx = x + STAR_PITCH * i + STAR_PITCH / 2
        pts = _star_points(cx, cy)
        if i < whole:
            d.polygon(pts, fill=fill)
        else:
            d.polygon(pts, outline=fill)
            if i == whole and half:
                d.polygon(_left_half(pts, cx), fill=fill)
    return x + STAR_PITCH * 5


def _count(n):
    try:
        return max(0, int(n))
    except (TypeError, ValueError, OverflowError):
        return 0


def _value_font(d, row, w):
    """The font of a row's second line in `main_menu`: 11 px, or 10 px for a favorite whose line only then fits `w` px.
    A line that fits neither stays at 11 px and is cut."""
    font, small = TEXT(11, "Medium"), TEXT(10, "Medium")
    value = one_line(row.value)
    if row.kind == "favorite" and d.textlength(value, font=font) > w >= d.textlength(value, font=small):
        return small
    return font


def main_menu(rows, sel, acc, title="Menu", current=None):
    """S10 Menu: three 37 px rows, the name in League Gothic and its value under it. Also the tape list.

    rows: `RowView`s (text and value; `stars` and `reviews` draw 5 stars and a count before the value).
    current: the index of the row marked with a dot (the tape now playing).
    References: S10a-menu, S10b-menu-scrolled, S10c-menu-end, S22a-this-day, S22b-this-day-scrolled, S24a-band-pick,
    S25d-favorites, S25e-favorites-status, S25f-favorites-empty.
    """
    sel = _clamped(sel, rows)
    im, d = _menu_frame(title, sel, len(rows))
    top = max(0, min(sel - 1, len(rows) - 3))
    for r, row in enumerate(rows[top:top + 3]):
        i = top + r
        y = 16 + r * 37
        muted = row.kind == "muted"  # a muted row is never the highlight: no bar and no chevron
        on = i == sel and not muted
        if on:
            d.rectangle((0, y, W - 4, y + 35), fill=acc)
        name = fit(d, one_line(row.text).upper(), DISPLAY(24), W - 30)
        d.text((7, y + 22), name, font=DISPLAY(24),
               fill=MUTE if muted else (BLACK if on else (acc if i == current else INK)), anchor="ls")
        ink = BLACK if on else MUTE
        if row.stars is None:
            _put(d, (8, y + 22), row.value, _value_font(d, row, W - 20), ink, W - 20)
        else:
            x = _stars(d, 8, y + 29, row.stars, ink)
            text = f"({_count(row.reviews)}) {one_line(row.value)}"
            _put(d, (x + 1, y + 22), text, TEXT(11, "Medium"), ink, W - 12 - x)
        if on:
            d.polygon([(W - 15, y + 12), (W - 15, y + 24), (W - 9, y + 18)], fill=BLACK)
        elif i == current:
            d.ellipse((W - 15, y + 9, W - 9, y + 15), fill=acc)
    _scrollbar(d, top, 3, len(rows), 16, 125)
    return im


def list_menu(title, rows, sel, acc, current=None, rot=0.0):
    """S11 Artist menu and S16 Speaker menu: four 27 px rows. Muted and searching rows are skipped by the knob.

    rows: `RowView`s. current: the text of the row marked with a dot. rot: turns the dots of a searching row.
    References: S11a-artist, S11b-artist-scrolled, S16a-speaker-searching, S16b-speaker, S16c-speaker-none.
    """
    sel = _clamped(sel, rows)
    im, d = _menu_frame(title, sel, len(rows))
    top = max(0, min(sel - 1, len(rows) - 4))
    current = None if current is None else one_line(current)
    for r, row in enumerate(rows[top:top + 4]):
        i = top + r
        y = 16 + r * 27
        on = i == sel
        t = one_line(row.text).upper()
        is_current = current is not None and one_line(row.text) == current
        x = 7
        if on:
            d.rectangle((0, y, W - 4, y + 25), fill=acc)
        if row.collection:
            rc = mini_record(row.collection, palette=row.palette, scene=row.scene)
            im.paste(rc, (6, y + 5), rc)
            x = 28
        maxw = W - x - 22
        f = shrink(d, t, (24, 21, 18), maxw)
        if row.kind == "searching":
            # The text leaves room for all three dots, so the row does not change width as they turn.
            f = DISPLAY(21)
            t = fit(d, t, f, maxw - d.textlength("...", font=f)) + "." * (1 + int(rot) % 3)
            d.text((x, y + 13), t, font=f, fill=MUTE, anchor="lm")
        else:
            col = BLACK if on else (MUTE if row.kind == "muted" else (acc if is_current else INK))
            d.text((x, y + 13), fit(d, t, f, maxw), font=f, fill=col, anchor="lm")
        if on:
            d.polygon([(W - 15, y + 7), (W - 15, y + 19), (W - 9, y + 13)], fill=BLACK)
        elif is_current:
            d.ellipse((W - 15, y + 10, W - 9, y + 16), fill=acc)
    _scrollbar(d, top, 4, len(rows), 16, 123)
    return im


def confirm(title, question, note, yes, sel, acc):
    """S13 Shut down?, Restart? and Set up Wi-Fi?: a question and two buttons. sel 0 = Cancel (the default), 1 = yes.

    References: S13a-confirm-shutdown, S13b-confirm-restart, S13e-confirm-wifi, S25h-favorite-remove.
    """
    # The title ends left of the black box at x 120, which hides the counter.
    im, d = _menu_frame(title, 0, 1, room=109)
    d.rectangle((W - 40, 0, W, 14), fill=BLACK)
    question = one_line(question).upper()
    f = shrink(d, question, (40, 34, 30), W - 10)
    _put(d, (5, 50), question, f, INK, W - 10, anchor="ls")
    if d.textlength(one_line(note), font=TEXT(12, "Medium")) <= 155:
        _put(d, (5, 56), note, TEXT(12, "Medium"), MUTE, 155)
    else:  # a long note takes two lines in a smaller size, above the buttons
        for i, line in enumerate(wrap(d, note, TEXT(10, "Medium"), 150, 2)):
            d.text((5, 53 + 10 * i), line, font=TEXT(10, "Medium"), fill=MUTE)
    for i, t in enumerate(("Cancel", yes)):
        y = 76 + i * 26
        on = sel == i
        if on:
            d.rectangle((0, y, W - 1, y + 24), fill=acc)
        _put(d, (7, y + 12), one_line(t).upper(), DISPLAY(22), BLACK if on else INK, 130, anchor="lm")
        if on:
            d.polygon([(W - 13, y + 6), (W - 13, y + 18), (W - 7, y + 12)], fill=BLACK)
    return im


def volume(level, acc):
    """S23 Volume: the level large and centred, a bar filled to it, and the hint at the foot.

    level: 0-100 (a value outside is held inside).
    References: S23a-volume, S23b-volume-zero.
    """
    level = min(100, _count(level))
    im, d = _menu_frame("Volume", 0, 1, room=109)
    d.rectangle((W - 40, 0, W, 14), fill=BLACK)  # hides the counter, as on the confirm screens
    d.text((W // 2, 66), str(level), font=DISPLAY(56), fill=INK, anchor="ms")
    d.rectangle((10, 76, W - 11, 83), fill=OFF)
    if level > 0:
        d.rectangle((10, 76, 10 + (W - 21) * level // 100 - 1, 83), fill=acc)
    _put(d, (W // 2, 108), "Turn a knob. Select when done.", TEXT(9, "Medium"), MUTE, W - 10, anchor="mm")
    return im


def info(pairs):
    """S12 Info: label and value pairs, 27 px apart. pairs: (label, value). Reference: S12-info."""
    im = Image.new("RGB", (W, H), BLACK)
    d = ImageDraw.Draw(im)
    label(d, (5, 1), "INFO", MUTE)
    for i, (k, v) in enumerate(list(pairs)[:4]):  # a fifth would start at y 124
        y = 16 + i * 27
        _put(d, (5, y), one_line(k).upper(), LABEL(), MUTE, W - 10)
        _put(d, (5, y + 12), v, TEXT(12), INK, W - 10)
    return im


# ================================================================= Notices


def notice(title, message, hint=None, color=AMBER):
    """S16 Speaker changed, S17 Sonos missing, S18 Couldn't play, S19 No Wi-Fi, S21 Wi-Fi setup refused or failed:
    a short-lived full-screen message.

    The title is in `color`, the message in League Gothic, the hint 12 px muted.
    References: S16d-speaker-set, S17-sonos-missing, S18-fetch-failed, S19-no-wifi, S21g-setup-failed,
    S21h-setup-refused, S21k-setup-cable, S25g-favorite-added.
    """
    im = Image.new("RGB", (W, H), BLACK)
    d = ImageDraw.Draw(im)
    label(d, (5, 1), fit(d, one_line(title).upper(), LABEL(), W - 10), color)
    msg = one_line(message).upper()
    f, lh, n = DISPLAY(30), 30, 2
    if len(wrap(d, msg, f, W - 10, 3)) > 2 or "…" in "".join(wrap(d, msg, f, W - 10, 2)):
        f, lh, n = DISPLAY(24), 25, 3
    for i, line in enumerate(wrap(d, msg, f, W - 10, n)):
        d.text((5, 16 + lh + lh * i - (lh - 24 if lh == 30 else 0)), line, font=f, fill=INK, anchor="ls")
    hint = one_line(hint)
    if hint:
        for i, line in enumerate(wrap(d, hint, TEXT(12, "Medium"), W - 10, 2)):
            d.text((5, 96 + 15 * i), line, font=TEXT(12, "Medium"), fill=MUTE)
    return im


# ================================================================= S08 Tape list


def tape_list(identifiers, sel, acc, playing_index=None, rows=None):
    """S08 Tapes: one row per tape (kind and the rest of its identifier), then Back.

    rows: `(kind, stars, reviews)` per identifier, or None (the kind is read from the identifier, no stars).
    References: S08-tape-list, S08b-tape-list-stars, S08c-tape-list-stars-5sel, S08d-tape-list-stars-0sel.
    """
    facts = rows if rows is not None and len(rows) == len(identifiers) else [(None, None, 0)] * len(identifiers)
    rows = [RowView(*tape_row(i, k), stars=st, reviews=n) for i, (k, st, n) in zip(identifiers, facts)]
    rows.append(RowView("Back", "Keep the current tape", kind="back"))
    return main_menu(rows, sel, acc, title="Tapes", current=playing_index)


# ================================================================= S21 Wi-Fi setup

QR_SCALE, QR_QUIET = 3, 4  # pixels per module, and modules of white around the code


def setup_qr(matrix, hint=None):
    """S21a, S21c Wi-Fi setup: the code that joins the open hotspot, black on white, with its quiet zone.

    matrix: rows of 0/1 bytes (1 is dark) without the quiet zone. The size follows `len(matrix)`: nothing here
    assumes a version. The code is centred at the top; `hint`, when given, is the muted line under it.
    References: S21a-setup-qr, S21c-setup-qr-menu.
    """
    modules = np.array([list(row) for row in matrix], dtype=bool)
    padded = np.pad(modules, QR_QUIET)
    code = Image.fromarray(np.where(padded, 0, 255).astype(np.uint8)).convert("RGB")
    code = code.resize((code.width * QR_SCALE, code.height * QR_SCALE), Image.NEAREST)
    im = Image.new("RGB", (W, H), BLACK)
    im.paste(code, ((W - code.width) // 2, 0))
    if hint:
        _put(ImageDraw.Draw(im), (W // 2, H - 3), hint, TEXT(12, "Medium"), MUTE, W - 5, anchor="ms")
    return im


def setup_text(ssid, hint=None):
    """S21b Wi-Fi setup, the words for the code: what to do and the name of the hotspot. Reference: S21b-setup-text."""
    im = Image.new("RGB", (W, H), BLACK)
    d = ImageDraw.Draw(im)
    label(d, (5, 1), "WI-FI SETUP", AMBER)
    for i, line in enumerate(wrap(d, "On your phone, join Wi-Fi", TEXT(14), W - 10, 2)):
        d.text((5, 20 + 18 * i), line, font=TEXT(14), fill=INK)
    name = one_line(ssid).upper()
    _put(d, (5, 84), name, shrink(d, name, (30, 24, 21), W - 10), INK, W - 10, anchor="ls")
    if hint:
        _put(d, (5, 96), hint, TEXT(12, "Medium"), MUTE, W - 10)
    return im
