"""gizzstream UI reference renderer (design handoff, 2026-12-13, final pass).

Every screen of the redesign, drawn with PIL at the panel's exact 160x128 size.
Moving art (records, travel, ambient scenes) comes from gizz_viz.py.
This file is the visual source of truth: the build should port these functions
(or import them) so its screens match the reference PNGs pixel for pixel.

Conventions
- All coordinates are landscape pixels, origin top-left, as in SPEC.md.
- Screens return an RGB image *before* panel conversion. Call `to_panel(im)`
  (ordered dither to RGB565 levels) on the full composed frame before pushing.
- Nothing here talks to hardware.
"""
import math, os, re
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import gizz_viz as viz
from gizz_viz import seed

W, H = 160, 128
HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = os.path.join(HERE, "assets", "fonts")

# ---------------------------------------------------------------- palette
BLACK = (0, 0, 0)
INK   = (255, 255, 255)   # primary text
MUTE  = (178, 178, 192)   # secondary text
FAINT = (92, 92, 108)     # tertiary, empty outlines
OFF   = (46, 46, 58)      # empty bars, dots, progress track
AMBER = (255, 190, 40)    # "what you're turning / attention"

# ---------------------------------------------------------------- type
_fc = {}
def _font(file, size):
    k = (file, size)
    if k not in _fc:
        _fc[k] = ImageFont.truetype(os.path.join(FONTS, file), size)
    return _fc[k]
def DISPLAY(size): return _font("LeagueGothic-Regular.ttf", size)
def TEXT(size, weight="SemiBold"): return _font(f"Inter-{weight}.otf", size)
def LABEL(): return TEXT(11, "Bold")

MON = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()
def fmt_date(m, d, y): return f"{MON[m-1]} {d} {y}"

# ---------------------------------------------------------------- bands
BANDS = {
    # collection: short name, accent, record palette (4 colors), year range
    "GratefulDead":                  ("Grateful Dead",    (255, 64, 84),  [(235, 35, 60), (255, 236, 214), (40, 90, 235), (14, 16, 70)],   (1965, 1995)),
    "DeadAndCompany":                ("Dead & Co",        (70, 215, 120), [(60, 200, 110), (255, 220, 120), (30, 70, 170), (8, 24, 30)],   (2015, 2026)),
    "JoeRussosAlmostDead":           ("JRAD",             (60, 220, 200), [(60, 220, 200), (250, 250, 240), (240, 80, 120), (10, 30, 50)],  (2013, 2026)),
    "DarkStarOrchestra":             ("DSO",              (160, 130, 255),[(150, 120, 255), (255, 170, 60), (30, 30, 120), (8, 8, 30)],     (1997, 2026)),
    "KingGizzardAndTheLizardWizard": ("King Gizzard",     (196, 255, 40), [(196, 255, 30), (255, 110, 0), (130, 20, 210), (14, 8, 40)],     (2010, 2026)),
    "BillyStrings":                  ("Billy Strings",    (255, 100, 210),[(255, 90, 200), (80, 230, 255), (250, 230, 80), (30, 10, 50)],   (2012, 2026)),
    "WidespreadPanic":               ("Widespread Panic", (255, 150, 30), [(255, 150, 30), (170, 40, 30), (250, 225, 180), (40, 12, 8)],    (1986, 2026)),
    "Phish":                         ("Phish",            (60, 160, 255), [(40, 150, 255), (255, 60, 60), (250, 250, 250), (8, 20, 60)],    (1983, 2026)),
}
NEUTRAL = [(255, 190, 40), (244, 244, 236), (96, 96, 120), (18, 18, 26)]  # boot, "All bands"

def _hsv(h, s, v):
    i = int(h * 6) % 6; f = h * 6 - int(h * 6)
    p, q, t = v * (1 - s), v * (1 - s * f), v * (1 - s * (1 - f))
    r, g, b = [(v, t, p), (q, v, p), (p, v, t), (p, q, v), (t, p, v), (v, p, q)][i]
    return (round(r * 255), round(g * 255), round(b * 255))

def band(collection):
    """Short name, accent, palette for any collection. Unknown bands get a
    stable color derived from the collection name (GZ-D-007)."""
    if collection in BANDS:
        n, a, p, _ = BANDS[collection]; return n, a, p
    h = (seed(collection) % 360) / 360.0
    if 0.10 < h < 0.16: h += 0.08          # keep clear of AMBER
    acc = _hsv(h, 0.70, 1.0)
    pal = [_hsv(h, 0.80, 0.95), _hsv((h + 0.5) % 1, 0.55, 1.0), _hsv((h + 0.25) % 1, 0.75, 0.75), _hsv(h, 0.6, 0.18)]
    name = "".join(" " + c if c.isupper() and i else c for i, c in enumerate(collection))
    return name, acc, pal

# ---------------------------------------------------------------- show art
_art = {}
def art(collection, date=(0, 0, 0), palette=None, scene=None):
    """Record art: a 200x200 still of a scene. A show uses its home scene (viz.show_scenes);
    a band on its own (menus, collecting) uses the first scene on the band's list."""
    key = (collection, tuple(date), scene)
    if key not in _art:
        if scene is None:
            scene = viz.show_scenes(collection, date)[0] if any(date) else viz.BAND_SCENES.get(collection, viz.GENERAL)[0]
        _art[key] = viz.texture(scene, collection, date, palette or band(collection)[2])
    return _art[key]
def neutral_art(): return art("TimeMachine", palette=NEUTRAL, scene="swirl")

def record(tex, R, rot=0.0, ring=None, label=True):
    """A record, RGBA, 2R x 2R, turned clockwise by `rot` radians. The art turns; the sheen stays put."""
    n = tex.width; d = n / 1.3
    im = tex.rotate(-math.degrees(rot), resample=Image.BICUBIC)
    im = im.resize((2 * R, 2 * R), Image.LANCZOS, box=((n - d) / 2, (n - d) / 2, (n + d) / 2, (n + d) / 2))
    yy, xx = np.mgrid[0:2 * R, 0:2 * R]; x = xx + .5 - R; y = yy + .5 - R; dist = np.hypot(x, y); r = dist / R
    sheen = np.clip(np.cos(2 * (np.arctan2(y, x) + 0.9)), 0, 1) ** 6 * np.clip(r * 1.2, 0, 1)
    col = np.asarray(im, np.float32) * 0.82 + sheen[..., None] * 70
    col *= np.clip(1.15 - 0.35 * r, 0, 1)[..., None]
    if label:
        edge = lambda rad: np.clip(rad * R - dist + 0.5, 0, 1)[..., None]      # soft-edged disc of radius rad
        col = col * (1 - edge(0.20)) + np.array(ring or (200, 200, 200), np.float32) * edge(0.20)
        col = col * (1 - edge(0.165)) + np.array((8, 8, 12), np.float32) * edge(0.165)
        col = col * (1 - edge(0.035)) + np.array((230, 230, 230), np.float32) * edge(0.035)
    a = np.clip(R - dist + 0.5, 0, 1) * 255
    return Image.fromarray(np.dstack([np.clip(col, 0, 255), a]).astype(np.uint8), "RGBA")

def mini_record(collection, rot=0.0, palette=None, scene=None):
    return record(art(collection, palette=palette, scene=scene), 8, rot, label=False)

# ---------------------------------------------------------------- panel conversion
_BAYER = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]) / 16 - 0.5
def to_panel(im, x0=0, y0=0):
    """Ordered dither to exact RGB565 levels, anchored to screen coordinates
    (pass the region's x0, y0 when converting a partial update)."""
    a = np.asarray(im.convert("RGB")).astype(np.float32); h, w = a.shape[:2]
    b = np.tile(_BAYER, (h // 4 + 2, w // 4 + 2))[y0 % 4:y0 % 4 + h, x0 % 4:x0 % 4 + w][..., None]
    out = np.empty_like(a)
    for c, bits in enumerate((5, 6, 5)):
        st = 255 / ((1 << bits) - 1)
        out[..., c] = np.clip(np.round((a[..., c] + b[..., 0] * st) / st), 0, (1 << bits) - 1) * st
    return Image.fromarray(out.astype(np.uint8))

# ---------------------------------------------------------------- text helpers
def fit(d, t, f, w):
    """Truncate with an ellipsis to fit width w."""
    if d.textlength(t, font=f) <= w: return t
    while t and d.textlength(t + "…", font=f) > w: t = t[:-1]
    return t.rstrip(" ,>-") + "…"

def wrap(d, t, f, w, lines):
    """Word-wrap to at most `lines`; the last line truncates with an ellipsis."""
    out, cur, words = [], "", t.split()
    for i, x in enumerate(words):
        c = (cur + " " + x).strip()
        if d.textlength(c, font=f) <= w: cur = c
        else:
            if len(out) == lines - 1: cur = fit(d, cur + " " + " ".join(words[i:]), f, w); break
            out.append(cur); cur = x
    out.append(cur)
    return [fit(d, l, f, w) for l in out]

def shrink(d, t, sizes, w, face=DISPLAY):
    """First size in `sizes` whose text fits width w (last one otherwise)."""
    for s in sizes:
        if d.textlength(t, font=face(s)) <= w: return face(s)
    return face(sizes[-1])

def label(d, xy, t, fill, anchor="la", backed=False):
    if backed:
        b = d.textbbox(xy, t, font=LABEL(), anchor=anchor); d.rectangle((b[0] - 5, 0, b[2] + 4, b[3] + 2), fill=BLACK)
    d.text(xy, t, font=LABEL(), fill=fill, anchor=anchor)

def chip(d, x, y, t, bg, fg=BLACK):
    w = int(d.textlength(t, font=LABEL())); d.rectangle((x, y + 1, x + w + 5, y + 12), fill=bg); d.text((x + 3, y), t, font=LABEL(), fill=fg)
    return x + w + 10

def clean_track(title, n):
    """GZ-D-015: drop track numbering, name the nameless. n is the 1-based position in the show."""
    t = (title or "").strip()
    m = re.match(r"^(?:(d\d+t\d+)|(\d{1,3}))[\s.\-_)]+(\S.*)$", t, flags=re.I)
    if m and (m.group(1) or m.group(2).startswith("0") or int(m.group(2)) == n): t = m.group(3).strip()
    return t if t and t.lower() not in ("audio track", "track", "untitled") else f"Track {n}"

# ---------------------------------------------------------------- shared pieces
REC_C, REC_R = (136, 34), 50          # record center and radius on Playing
SPIN_BOX = (84, 0, 76, 66)            # x, y, w, h pushed each spin frame
PANEL_Y = 66                          # top of the black text panel
SPIN = 2 * math.pi * (100 / 3) / 60   # 33 1/3 rpm in radians per second (0.1745 rad per frame at 20 fps)

def _status_icon(d, state, acc, y0=110):
    if state == "play":    d.polygon([(5, y0 + 2), (5, y0 + 12), (12, y0 + 7)], fill=acc)
    elif state == "pause": d.rectangle((5, y0 + 2, 7, y0 + 12), fill=AMBER); d.rectangle((10, y0 + 2, 12, y0 + 12), fill=AMBER)
    else:                  d.rectangle((5, y0 + 3, 13, y0 + 11), fill=MUTE)

def _progress(d, frac, acc, thick=False, track=OFF):
    y = 123 if thick else 125
    d.rectangle((0, y, W - 1, 127), fill=track)
    if frac > 0: d.rectangle((0, y, max(0, int(W * frac) - 1), 127), fill=acc)

def _show_art(s): return art(s["collection"], s["date"])

def zoomed_record(s, rot, k):
    """The record between its corner (k = 0) and filling the screen (k = 1), on black.
    At k = 1 the art lines up with the show's full-screen scene at t = 0."""
    tex = _show_art(s); acc = band(s["collection"])[1]
    e = k * k * (3 - 2 * k)
    R = REC_R + (viz.FULL_R - REC_R) * e; cx = REC_C[0] + (79.5 - REC_C[0]) * e; cy = REC_C[1] + (63.5 - REC_C[1]) * e
    side = 2 * 1.3 * R
    big = tex.rotate(-math.degrees(rot), resample=Image.BICUBIC).resize((round(side), round(side)), Image.BICUBIC)
    im = Image.new("RGB", (W, H), BLACK); im.paste(big, (round(cx - side / 2), round(cy - side / 2)))
    yy, xx = np.mgrid[0:H, 0:W]; x = xx + .5 - cx - .5; y = yy + .5 - cy - .5; dist = np.hypot(x, y); r = dist / R
    col = np.asarray(im, np.float32)
    sheen = np.clip(np.cos(2 * (np.arctan2(y, x) + 0.9)), 0, 1) ** 6 * np.clip(r * 1.2, 0, 1)
    shaded = (col * 0.82 + sheen[..., None] * 70) * np.clip(1.15 - 0.35 * r, 0, 1)[..., None]
    col = shaded * (1 - e) + col * e                                         # record lighting fades out as it opens
    edge = lambda rad: np.clip(rad * R - dist + 0.5, 0, 1)[..., None] * (1 - e)
    col = col * (1 - edge(0.20)) + np.array(acc, np.float32) * edge(0.20)
    col = col * (1 - edge(0.165)) + np.array((8, 8, 12), np.float32) * edge(0.165)
    col = col * (1 - edge(0.035)) + np.array((230, 230, 230), np.float32) * edge(0.035)
    col *= np.clip(R * (1 + 0.3 * e) - dist + 0.5, 0, 1)[..., None]         # the disc edge grows faster than the art
    return Image.fromarray(np.clip(col, 0, 255).astype(np.uint8))

def hold_bar(im, text, frac):
    """Shown from 0.25 s into a hold until it fires at 0.7 s (GZ-D-018)."""
    d = ImageDraw.Draw(im); d.rectangle((0, 0, W - 1, 16), fill=BLACK)
    label(d, (5, 1), text, AMBER); d.rectangle((0, 14, W - 1, 16), fill=OFF); d.rectangle((0, 14, int((W - 1) * frac), 16), fill=AMBER)
    return im

# ================================================================= S6/S7 Playing
def playing_ui(s, state="play", seek=None, pending=None):
    """Everything on Playing except the record, as an RGBA layer."""
    name, acc, pal = band(s["collection"])
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(ov); m, dd, y = s["date"]
    label(d, (5, 1), name.upper(), acc, backed=True)
    d.text((4, 34), f"{MON[m-1]} {dd}", font=DISPLAY(23), fill=INK, anchor="ls")
    d.text((4, 64), str(y), font=DISPLAY(40), fill=INK, anchor="ls")
    d.rectangle((0, PANEL_Y, W, H), fill=BLACK)
    d.text((5, 66), fit(d, s.get("venue") or "Venue unknown", TEXT(12, "Medium"), W - 10), font=TEXT(12, "Medium"), fill=MUTE)
    if state == "stop":    lines, sub = ["Stopped"], "Press PLAY to start over"
    elif state == "ended": lines, sub = ["End of show"], "PLAY to hear it again"
    else: lines, sub = wrap(d, clean_track(s["track"], s["n"]), TEXT(14), W - 10, 2), None
    for i, l in enumerate(lines): d.text((5, 80 + i * 15), l, font=TEXT(14), fill=INK)
    if sub: d.text((5, 95), sub, font=TEXT(12, "Medium"), fill=MUTE)
    _status_icon(d, "stop" if state in ("stop", "ended") else state, acc)
    if seek:
        delta, pos, dur = seek
        x = chip(d, 17, 110, f"{'+' if delta > 0 else '−'}{abs(delta)}s", AMBER)
        d.text((x - 2, 110), f"{pos // 60}:{pos % 60:02d} / {dur // 60}:{dur % 60:02d}", font=LABEL(), fill=INK)
        _progress(d, pos / dur, acc, thick=True)
    else:
        c = f"{s['n']}/{s['N']}"; d.text((17, 110), c, font=LABEL(), fill=INK)
        x = 17 + int(d.textlength(c, font=LABEL())) + 6
        if s.get("sbd"): x = chip(d, x, 110, "SBD", acc)
        if s.get("flac"): x = chip(d, x, 110, "FLAC", acc)
        if s.get("offline"): x = chip(d, x, 110, "OFFLINE", AMBER)
        elif s.get("room"):
            rf = LABEL() if d.textlength(s["room"], font=LABEL()) <= W - 7 - x else TEXT(10, "Bold")
            d.text((W - 5, 111 if rf.size == 10 else 110), fit(d, s["room"], rf, W - 7 - x), font=rf, fill=MUTE, anchor="ra")
        if state in ("play", "pause"): _progress(d, s.get("frac", 0), acc)
    return ov

def playing(s, rot=0.0, state="play", seek=None, ui=1.0, k=0.0):
    """state: play | pause | stop | ended.  seek: None or (delta_s, pos_s, dur_s).
    ui: opacity of the text layer.  k: how far the record has opened (see zoomed_record)."""
    name, acc, pal = band(s["collection"])
    if k > 0: im = zoomed_record(s, rot, k)
    else:
        im = Image.new("RGB", (W, H), BLACK); rc = record(_show_art(s), REC_R, rot, ring=acc)
        if state in ("stop", "ended"):
            rc = Image.merge("RGBA", [*[c.point(lambda v: int(v * 0.45)) for c in rc.split()[:3]], rc.getchannel("A")])
        im.paste(rc, (REC_C[0] - REC_R, REC_C[1] - REC_R), rc)
    if ui <= 0: return im
    ov = playing_ui(s, state, seek)
    if ui < 1: ov.putalpha(ov.getchannel("A").point(lambda v: int(v * ui)))
    im.paste(ov, (0, 0), ov); return im

# ================================================================= Ambient (GZ-D-020)
_scenes = {}
def scene_for(s, step=0, name=None):
    """A live scene for a show. step 0 is the show's home scene (the one on its record);
    each track change while ambient moves one step along the show's list (GZ-D-020)."""
    names = viz.show_scenes(s["collection"], s["date"]); name = name or names[step % len(names)]
    track = s["n"] if step else 0                      # step 0 matches the record art exactly
    key = (s["collection"], tuple(s["date"]), name, track)
    if key not in _scenes: _scenes[key] = viz.make_scene(name, s["collection"], s["date"], band(s["collection"])[2], track)
    return _scenes[key]

def scene_frame(sc, t):
    """One full-screen frame of a scene as an RGB image (undithered; to_panel dithers at the end)."""
    idx = sc.frame(t); return Image.fromarray(np.clip(viz.fog(sc, viz.smooth_rgb(sc, idx)), 0, 255).astype(np.uint8))

def ambient(s, t, sc=None, title=0.0):
    """Full-screen art with a 3 px progress line. title: 0..1 opacity of the track-change caption."""
    name, acc, pal = band(s["collection"]); sc = sc or scene_for(s)
    im = scene_frame(sc, t); d = ImageDraw.Draw(im)
    if title > 0:
        cap = Image.new("RGBA", (W, H), (0, 0, 0, 0)); cd = ImageDraw.Draw(cap)
        lines = wrap(cd, clean_track(s["track"], s["n"]), TEXT(14), W - 10, 2); top = 108 - 15 * len(lines)
        cd.rectangle((0, top - 16, W, 124), fill=BLACK)
        cd.text((5, top - 14), f"{s['n']}/{s['N']}", font=LABEL(), fill=acc)
        m, dd, y = s["date"]; cd.text((W - 5, top - 14), fmt_date(m, dd, y), font=LABEL(), fill=MUTE, anchor="ra")
        for i, l in enumerate(lines): cd.text((5, top + 1 + i * 15), l, font=TEXT(14), fill=INK)
        cap.putalpha(cap.getchannel("A").point(lambda v: int(v * title))); im.paste(cap, (0, 0), cap)
    _progress(d, s.get("frac", 0), acc, track=BLACK)
    return im

# ================================================================= S4 Dial
SLOTS = [(3, 52), (60, 31), (96, 61)]   # x, width of the month, day and year reels (League Gothic 42).
                                        # Month sits right in its reel, day centered, year left, so the date reads as one line.
REEL_Y, REEL_H = 17, 36                 # reels clip to y 17..52

def _reel(text, color, old=None, p=1.0, direction=1, w=52, align="m"):
    """One reel of the date. p < 1: `old` is rolling out and `text` rolling in.
    direction +1: the new value comes up from below (knob turned forward)."""
    tile = Image.new("RGB", (w, REEL_H), BLACK); d = ImageDraw.Draw(tile)
    x = {"l": 0, "m": w / 2, "r": w}[align]; off = round((1 - p) * REEL_H) * direction
    d.text((x, 33 + off), text, font=DISPLAY(42), fill=color, anchor=align + "s")
    if old is not None and p < 1: d.text((x, 33 + off - REEL_H * direction), old, font=DISPLAY(42), fill=color, anchor=align + "s")
    return tile

def dial(s, show_days, year_counts, hot=None, settled=True, now_playing=None, footer="auto",
         top_left=None, hint=False, flash_off=False, roll=None):
    """show_days: set of days in this month with shows.  year_counts: {year: n}.
    hot: 0/1/2 = part being turned (amber).  now_playing: playing show dict or None.
    footer: 'years' | 'now' | 'auto' (years unless something is playing).
    roll: None or (old_text, progress 0..1, direction +1/-1) for the hot reel."""
    name, acc, _ = band(s["collection"])
    im = Image.new("RGB", (W, H), BLACK); d = ImageDraw.Draw(im); m, dd, y = s["date"]
    has = dd in show_days
    if top_left: label(d, (5, 1), top_left, AMBER)
    else: label(d, (5, 1), name.upper(), acc)
    if not top_left and settled and has and s.get("tapes", 1) > 1: label(d, (W - 5, 1), f"{s['tapes']} TAPES", MUTE, "ra")
    parts = [MON[m - 1], str(dd), s.get("year_text", str(y))]
    if d.textlength(parts[2], font=DISPLAY(42)) <= SLOTS[2][1]:
        for i, (p, (sx, sw)) in enumerate(zip(parts, SLOTS)):
            r = roll if (roll and hot == i) else (None, 1.0, 1)
            im.paste(_reel(p, AMBER if hot == i else INK, r[0], r[1], r[2], sw, "rml"[i]), (sx, REEL_Y))
    else:                                # a year range: one centered line, shrunk to fit, no rolling
        for size in (40, 36, 32):
            f = DISPLAY(size); gap = round(9 * size / 48); tw = sum(d.textlength(p, font=f) for p in parts) + 2 * gap
            if tw <= W - 6: break
        x = (W - tw) / 2
        for i, p in enumerate(parts):
            d.text((x, 50), p, font=f, fill=AMBER if hot == i else INK, anchor="ls"); x += d.textlength(p, font=f) + gap
    if hint:
        for (sx, sw), t in zip(SLOTS, ("MONTH", "DAY", "YEAR")): label(d, (sx + sw / 2, 54), t, AMBER, "ma")
        d.text((5, 70), "then press SELECT to play", font=TEXT(12, "Medium"), fill=INK)
    elif settled:
        if has:
            for i, l in enumerate(wrap(d, s.get("venue") or "Venue unknown", TEXT(13), W - 10, 2)):
                d.text((5, 57 + i * 15), l, font=TEXT(13), fill=INK)
        elif not year_counts.get(y):
            d.text((5, 57), f"No shows in {y}", font=TEXT(13), fill=MUTE)
            d.text((5, 72), "Turn YEAR for more", font=TEXT(13), fill=AMBER)
        else:
            d.text((5, 57), "No show this date", font=TEXT(13), fill=MUTE)
            if not flash_off: d.text((5, 72), "Press DAY for the next", font=TEXT(13), fill=AMBER)
    mdays = [31, 29 if y % 4 == 0 else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][m - 1]
    for i in range(1, mdays + 1):
        x = 3 + (i - 1) * 5; on = i in show_days
        if i == dd: d.rectangle((x - 1, 91, x + 3, 98), fill=AMBER if on else BLACK, outline=AMBER)
        else: d.rectangle((x, 94, x + 2, 96), fill=acc if on else OFF)
    if footer == "auto": footer = "now" if now_playing else "years"
    if footer == "years":
        y0, y1 = BANDS.get(s["collection"], (0, 0, 0, (min(year_counts), max(year_counts))))[3]
        n = y1 - y0 + 1; mx = max(year_counts.values()) or 1
        for i in range(n):
            v = year_counts.get(y0 + i, 0); x0 = 5 + int(i * 150 / n); x1 = max(x0, 5 + int((i + 1) * 150 / n) - 2)
            h = max(1, round(19 * v / mx)) if v else 1
            d.rectangle((x0, 124 - h, x1, 124), fill=AMBER if y0 + i == y else (acc if v else OFF))
    else:
        p = now_playing; pm, pd, py = p["date"]; pacc = band(p["collection"])[1]
        d.polygon([(5, 107), (5, 117), (12, 112)], fill=pacc)
        t = fmt_date(pm, pd, py); d.text((17, 105), t, font=LABEL(), fill=INK)
        tx = 17 + d.textlength(t, font=LABEL()) + 6
        d.text((tx, 105), fit(d, clean_track(p["track"], p["n"]), TEXT(11, "Medium"), W - 5 - tx), font=TEXT(11, "Medium"), fill=MUTE)
        _progress(d, p.get("frac", 0), pacc)
    return im

# ================================================================= S5/S9 Travel
def travel(s, t, year_shown, chip_text=None):
    """t: seconds since Select. The show's colors as a tunnel, the year counting back."""
    name, acc, pal = band(s["collection"])
    im = scene_frame(scene_for(s, name="tunnel"), t); d = ImageDraw.Draw(im)
    tx = str(year_shown); w = d.textlength(tx, font=DISPLAY(58))
    d.rounded_rectangle((W / 2 - w / 2 - 9, 30, W / 2 + w / 2 + 9, 88), 8, fill=BLACK)
    d.text((W / 2, 59), tx, font=DISPLAY(58), fill=INK, anchor="mm")
    m, dd, _ = s["date"]; tx = chip_text or f"{MON[m-1]} {dd}"; f = TEXT(13, "Bold"); w = d.textlength(tx, font=f)
    d.rounded_rectangle((W / 2 - w / 2 - 7, 96, W / 2 + w / 2 + 7, 114), 5, fill=BLACK)
    d.text((W / 2, 105), tx, font=f, fill=acc, anchor="mm")
    return im

def travel_years(from_year, to_year, frames=20):
    """Year shown on each travel frame: eased count from -> to, then holds."""
    out = []
    for i in range(frames):
        t = (i + 1) / frames; t = 1 - (1 - t) ** 3
        out.append(round(from_year + (to_year - from_year) * t))
    return out

def landing(s, i, rot, last_travel):
    """20 fps. Frames 0-3: travel dissolves into the show's record art, full screen.
    4-11: the record shrinks into its corner. 12-15: the text fades in."""
    if i < 4:  return Image.blend(last_travel, zoomed_record(s, rot, 1.0), (i + 1) / 4)
    if i < 12: return playing(s, rot, ui=0, k=1 - (i - 3) / 8)
    return playing(s, rot, ui=(i - 11) / 4)

def opening(s, i, rot, t=0.0):
    """Playing -> Ambient at 20 fps. Frames 0-3: text fades. 4-13: record opens to full screen.
    14-21: dissolve into the live scene."""
    if i < 4:  return playing(s, rot, ui=1 - (i + 1) / 4)
    if i < 14: return playing(s, rot, ui=0, k=(i - 3) / 10)
    return Image.blend(zoomed_record(s, rot, 1.0), ambient(s, t), (i - 13) / 8)

def closing(s, i, rot, last_ambient):
    """Ambient -> Playing at 20 fps, on any button. Frames 0-2: dissolve to the record art.
    3-8: the record shrinks into its corner. 9-11: the text fades in."""
    if i < 3: return Image.blend(last_ambient, zoomed_record(s, rot, 1.0), (i + 1) / 3)
    if i < 9: return playing(s, rot, ui=0, k=1 - (i - 2) / 6)
    return playing(s, rot, ui=(i - 8) / 3)

# ================================================================= S1/S2 Boot, switching, shutdown
def boot(rot, title=("TIME", "MACHINE"), status="Connecting to Wi-Fi", sub="This can take a minute",
         tex=None, ring=AMBER, title_color=INK):
    im = Image.new("RGB", (W, H), BLACK)
    rc = record(tex or neutral_art(), REC_R, rot, ring=ring); im.paste(rc, (REC_C[0] - REC_R, REC_C[1] - REC_R), rc)
    d = ImageDraw.Draw(im)
    for i, t in enumerate(title):
        f = DISPLAY(30); b = d.textbbox((4, 30 + 32 * i), t, font=f, anchor="ls")
        if b[2] > 84: d.rectangle((0, b[1] - 2, b[2] + 4, b[3] + 2), fill=BLACK)
        d.text((4, 30 + 32 * i), t, font=f, fill=title_color, anchor="ls")
    d.rectangle((0, PANEL_Y, W, H), fill=BLACK)
    d.text((5, 72), status, font=TEXT(14), fill=INK)
    d.text((5, 90), sub, font=TEXT(12, "Medium"), fill=MUTE)
    return im

def switching(collection, rot):
    name, acc, pal = band(collection)
    words = name.upper().split(); lines = [" ".join(words[:-1]), words[-1]] if len(words) > 1 else [words[0], ""]
    if len(lines[0]) > 11: lines = [words[0], " ".join(words[1:])]
    return boot(rot, title=lines, status="Switching bands", sub="Back in a few seconds", tex=art(collection), ring=acc, title_color=acc)

# ================================================================= S3 Collecting
def collecting(collections, done, rot, count):
    """done = index of the band now loading; count = shows collected so far."""
    im = Image.new("RGB", (W, H), BLACK); d = ImageDraw.Draw(im); n = len(collections)
    label(d, (5, 1), "COLLECTING SHOWS", MUTE); label(d, (W - 5, 1), f"{done + 1}/{n}", MUTE, "ra")
    d.text((4, 66), f"{count:,}", font=DISPLAY(54), fill=INK, anchor="ls")
    d.text((5, 72), fit(d, band(collections[done])[0], TEXT(14), W - 10), font=TEXT(14), fill=INK)
    d.text((5, 88), "First time only", font=TEXT(12, "Medium"), fill=MUTE)
    step = min(19, 150 // n)
    for i, c in enumerate(collections):
        cx, cy = 14 + i * step, 114
        if i <= done:
            rc = mini_record(c, rot if i == done else 0); im.paste(rc, (cx - 8, cy - 8), rc)
            if i == done: d.ellipse((cx - 11, cy - 11, cx + 10, cy + 10), outline=INK)
        else: d.ellipse((cx - 8, cy - 8, cx + 7, cy + 7), outline=FAINT)
    return im

# ================================================================= Menus (GZ-D-012)
def _menu_frame(title, pos, total):
    im = Image.new("RGB", (W, H), BLACK); d = ImageDraw.Draw(im)
    label(d, (5, 1), title.upper(), MUTE); label(d, (W - 5, 1), f"{pos + 1}/{total}", MUTE, "ra")
    return im, d

def _scrollbar(d, top, visible, total, y0, y1):
    if total <= visible: return
    d.rectangle((W - 2, y0, W - 1, y1), fill=OFF)
    h = max(6, (y1 - y0) * visible // total); yy = y0 + (y1 - y0 - h) * top // max(1, total - visible)
    d.rectangle((W - 2, yy, W - 1, yy + h), fill=MUTE)

def main_menu(rows, sel, acc, title="Menu", current=None):
    """rows: [(LABEL, value)]. Three 37 px rows: name in League Gothic, value under it.
    Also used for the tape list. `current` marks one row with a dot (the tape now playing)."""
    im, d = _menu_frame(title, sel, len(rows))
    top = max(0, min(sel - 1, len(rows) - 3))
    for r, (t, v) in enumerate(rows[top:top + 3]):
        i = top + r; y = 16 + r * 37; on = i == sel
        if on: d.rectangle((0, y, W - 4, y + 35), fill=acc)
        d.text((7, y + 22), fit(d, t.upper(), DISPLAY(24), W - 30), font=DISPLAY(24), fill=BLACK if on else (acc if i == current else INK), anchor="ls")
        d.text((8, y + 22), fit(d, v, TEXT(11, "Medium"), W - 20), font=TEXT(11, "Medium"), fill=BLACK if on else MUTE)
        if on: d.polygon([(W - 15, y + 12), (W - 15, y + 24), (W - 9, y + 18)], fill=BLACK)
        elif i == current: d.ellipse((W - 15, y + 9, W - 9, y + 15), fill=acc)
    _scrollbar(d, top, 3, len(rows), 16, 125)
    return im

def list_menu(title, rows, sel, acc, current=None, rot=0.0):
    """rows: dicts {text, kind: 'item'|'back'|'muted'|'searching', palette?, collection?}.
    Four 27 px rows. Muted/searching rows are skipped by the knob."""
    im, d = _menu_frame(title, sel, len(rows))
    top = max(0, min(sel - 1, len(rows) - 4))
    for r, row in enumerate(rows[top:top + 4]):
        i = top + r; y = 16 + r * 27; on = i == sel; t = row["text"].upper(); kind = row.get("kind", "item")
        x = 7
        if on: d.rectangle((0, y, W - 4, y + 25), fill=acc)
        if row.get("collection"):
            rc = mini_record(row["collection"], palette=row.get("palette"), scene=row.get("scene")); im.paste(rc, (6, y + 5), rc); x = 28
        maxw = W - x - 22
        f = shrink(d, t, (24, 21, 18), maxw)
        if kind == "searching":
            dots = "." * (1 + int(rot) % 3)
            d.text((x, y + 13), t + dots, font=DISPLAY(21), fill=MUTE, anchor="lm")
        else:
            col = BLACK if on else (MUTE if kind in ("muted",) else (acc if row["text"] == current else INK))
            d.text((x, y + 13), fit(d, t, f, maxw), font=f, fill=col, anchor="lm")
        if on: d.polygon([(W - 15, y + 7), (W - 15, y + 19), (W - 9, y + 13)], fill=BLACK)
        elif row["text"] == current: d.ellipse((W - 15, y + 10, W - 9, y + 16), fill=acc)
    _scrollbar(d, top, 4, len(rows), 16, 123)
    return im

def confirm(title, question, note, yes, sel, acc):
    """sel 0 = Cancel (default), 1 = yes."""
    im, d = _menu_frame(title, 0, 1); d.rectangle((W - 40, 0, W, 14), fill=BLACK)
    d.text((5, 50), question.upper(), font=shrink(d, question.upper(), (40, 34, 30), W - 10), fill=INK, anchor="ls")
    d.text((5, 56), note, font=TEXT(12, "Medium"), fill=MUTE)
    for i, t in enumerate(("Cancel", yes)):
        y = 76 + i * 26; on = sel == i
        if on: d.rectangle((0, y, W - 1, y + 24), fill=acc)
        d.text((7, y + 12), t.upper(), font=DISPLAY(22), fill=BLACK if on else INK, anchor="lm")
        if on: d.polygon([(W - 13, y + 6), (W - 13, y + 18), (W - 7, y + 12)], fill=BLACK)
    return im

def info(pairs, acc):
    im = Image.new("RGB", (W, H), BLACK); d = ImageDraw.Draw(im)
    label(d, (5, 1), "INFO", MUTE)
    for i, (k, v) in enumerate(pairs):
        y = 16 + i * 27
        d.text((5, y), k.upper(), font=LABEL(), fill=MUTE)
        d.text((5, y + 12), fit(d, v, TEXT(12), W - 10), font=TEXT(12), fill=INK)
    return im

# ================================================================= Notices
def notice(title, message, hint=None, color=AMBER):
    """Short-lived full-screen message. Title in color, message 14 px, hint 12 px muted."""
    im = Image.new("RGB", (W, H), BLACK); d = ImageDraw.Draw(im)
    label(d, (5, 1), title.upper(), color)
    msg = message.upper(); f, lh, n = DISPLAY(30), 30, 2
    if len(wrap(d, msg, f, W - 10, 3)) > 2 or "…" in "".join(wrap(d, msg, f, W - 10, 2)): f, lh, n = DISPLAY(24), 25, 3
    for i, l in enumerate(wrap(d, msg, f, W - 10, n)): d.text((5, 16 + lh + lh * i - (lh - 24 if lh == 30 else 0)), l, font=f, fill=INK, anchor="ls")
    if hint:
        for i, l in enumerate(wrap(d, hint, TEXT(12, "Medium"), W - 10, 2)):
            d.text((5, 96 + 15 * i), l, font=TEXT(12, "Medium"), fill=MUTE)
    return im

# ================================================================= S08 Tape list
SOURCES = {"sbd": "SOUNDBOARD", "aud": "AUDIENCE", "mtx": "MATRIX", "matrix": "MATRIX", "fm": "FM BROADCAST"}
def tape_row(identifier):
    """Menu row for a tape: (source, rest of the identifier), e.g. ("SOUNDBOARD", "hicks.4982.sbeok.shnf")."""
    toks = identifier.split(".")
    src = next((SOURCES[t.lower()] for t in toks if t.lower() in SOURCES), "RECORDING")
    rest = ".".join(t for t in toks[1:] if t.lower() not in SOURCES)
    return src, rest or identifier

def tape_list(identifiers, sel, acc, playing_index=None):
    return main_menu([tape_row(i) for i in identifiers] + [("Back", "Keep the current tape")], sel, acc, title="Tapes", current=playing_index)
