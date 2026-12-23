"""Favorites. A show you keep gets its own postmark, made from its town, its band and its date. The mark flies up and is a heart from then on."""

import math

import numpy as np
from PIL import Image, ImageDraw

from . import places
from .core import dim, ease, mix, noise2, out_cubic, over, Rand, seed, window, XX, YY
from .dial import dial
from .letters import BOLD, Face, MON
from .lists import rows
from .playing import playing
from .standing import HEART

WIDE = Face("SpecialGothicExpandedOne.ttf")
COND = Face("SpecialGothicCondensedOne.ttf")
PX, PY, PR = 44.0, 41.0, 35.0  # it lands where the date stands, and holds the date itself
SX, SY = 9.5, 8.8  # and its heart stands before the band's name, where the sky is always dark


def _arc(d_img, text, face, cap, ss, c, r, mid, inside, track):
    """Letters round a circle, on a picture of ss pixels for each of ours."""
    f = face.big(cap, ss)
    ws = [face.width(ch, cap) + track for ch in text]
    sgn = -1 if inside else 1
    a = mid - sgn * sum(ws) / 2 / r * 180 / math.pi
    n = int(cap * 4 * ss)
    for ch, w in zip(text, ws):
        a += sgn * w / 2 / r * 180 / math.pi
        if ch != " ":
            im = Image.new("L", (n, n), 0)
            ImageDraw.Draw(im).text((n / 2, n / 2), ch, font=f, fill=255, anchor="ms")
            im = im.rotate(-(a + 90) if not inside else -(a - 90), resample=Image.BICUBIC, center=(n / 2, n / 2))
            rr = r if not inside else r + cap
            x, y = (c + math.cos(math.radians(a)) * rr) * ss, (c + math.sin(math.radians(a)) * rr) * ss
            d_img.paste(255, (int(x - n / 2), int(y - n / 2)), im)
        a += sgn * w / 2 / r * 180 / math.pi


def _fit_arc(t, r, arc=150):
    """(text, face, cap, tracking) for a text round a circle: wide letters for a short name, narrow ones for a long one. Nothing is cut."""
    room = r * math.radians(arc)
    for face, caps in ((WIDE, (6.2, 5.8)), (BOLD, (7.2, 6.8, 6.4, 6, 5.6, 5.2, 4.8, 4.4))):
        for cap in caps:
            for tr in (1.4, 0.9, 0.5):
                if sum(face.width(c, cap) + tr for c in t) <= room:
                    return t, face, cap, tr
    return " ".join(t.split()[:-1]) and _fit_arc(" ".join(t.split()[:-1]), r, arc) or (t[:18], BOLD, 4.4, 0.5)


def postmark_mask(st):
    """The round postmark of a show: its town over the top, the band below, the date across the middle. As a mask 2(R+3) wide."""
    v, p = st.v, st.p
    ss, c, R = 6, PR + 4, PR
    n = int(2 * c)
    im = Image.new("L", (n * ss, n * ss), 0)
    d = ImageDraw.Draw(im)
    for r, w in ((R, 2.0), (R - 13.5, 1.0)):
        d.ellipse([(c - r) * ss, (c - r) * ss, (c + r) * ss, (c + r) * ss], outline=255, width=int(w * ss))
    top = places.place_name(p).upper() or p["hall"].upper() or "ON THE ROAD"
    used = 0.0
    for text, mid, inside in ((top.replace(", ", " "), -90, False), (v.band.upper(), 90, True)):
        t, face, cap, tr = _fit_arc(text, R - 10, 165 if not inside else min(225, 340 - used))
        used = math.degrees(sum(face.width(ch, cap) + tr for ch in t) / (R - 10))
        _arc(im, t, face, cap, ss, c, R - 10 - (0.2 if inside else 0), mid, inside, tr)
    for t, q, y in ((f"{MON[v.date[0] - 1]} {v.date[1]}", 14.0, c - 1.5), (str(v.date[2]), 14.0, c + 16.0)):
        d.text((c * ss, y * ss), t, font=COND.big(q, ss), fill=255, anchor="ms")
    im = im.rotate(9, resample=Image.BICUBIC)
    m = np.asarray(im.resize((n, n), Image.BOX), np.float32) / 255
    Y, X = np.mgrid[0:n, 0:n].astype(np.float32)
    worn = noise2(Rand(seed(v.code, *v.date, "wear")), X, Y, 3, 8)  # an inked rubber stamp never prints evenly
    return m * np.clip(1 - 0.42 * np.clip(worn - 0.1, 0, 1), 0, 1)


def _at(img, m, cx, cy, k, a, color):
    """The mask m, scaled by k, with its middle at (cx, cy)."""
    if k != 1:
        n = max(2, int(round(m.shape[0] * k)))
        m = np.asarray(Image.fromarray((m * 255).astype(np.uint8)).resize((n, n), Image.BOX if k < 1 else Image.BICUBIC), np.float32) / 255
    s, q = window(m, int(round(cx - m.shape[1] / 2)), int(round(cy - m.shape[0] / 2)))
    if s is not None:
        over(img[s], color, q * a)
    return img


LENGTH = 2.0  # seconds, as long as the notice stays
DOWN, FLY, HOME = 0.10, 1.25, 1.62  # it lands, it takes off, it is a heart
ADDED = "Favorite added"


def prepare(st):
    """The show's postmark. It takes a quarter of a second to cut on the box, so it is asked for while YEAR is still being held."""
    return st.keep("postmark", lambda: postmark_mask(st))


def saving(st, s, draw):
    """s seconds after a show is kept: the date gives way to the show's own postmark, which then flies up and is a heart.
    draw(date, kept, heart_r, flip): the screen underneath, Playing or the Dial, with its notice."""
    ink = (255, 244, 222)
    flip = min(1.0, (s + 0.034) / 0.23, max(0.0, (LENGTH - s) / 0.23))  # the sign turns to the notice, and back again
    if s < DOWN:  # its shadow comes down first
        r = np.hypot(XX - PX, YY - PY)
        q = (s + 0.034) / DOWN
        return dim(draw(date=True, kept=False, heart_r=5.2, flip=flip), 1 - 0.8 * q * np.clip(1.5 - r / (60 - 26 * q), 0, 1) * 0.95)
    m = prepare(st)
    if s < FLY:
        img = draw(date=False, kept=False, heart_r=5.2, flip=flip)
        q = s - DOWN
        _at(img, m, PX, PY, 1.10 if q < 0.034 else 1, 1, ink)
        if q < 0.034:  # the thump
            img[2:] = img[:-2].copy()
        elif q < 0.10:
            img[:-1] = img[1:].copy()
        return img
    if s < HOME:
        e = ease((s - FLY) / (HOME - FLY))
        img = draw(date=False, kept=False, heart_r=5.2, flip=flip)
        full = draw(date=True, kept=True, heart_r=0, flip=flip)  # the band's name has already made room
        img[:80] = img[:80] * (1 - e) + full[:80] * e
        return _at(img, m, PX + (SX - PX) * e, PY + (SY - PY) * e, 1 - 0.84 * e, 1 - 0.3 * e, mix(ink, HEART, e))
    q = min(1.0, (s - HOME) / 0.28)
    img = draw(date=True, kept=True, heart_r=round((5.2 + 4.2 * (1 - out_cubic(q))) * 8) / 8, flip=flip)
    over(
        img[:26, :34],
        (255, 226, 200),
        np.exp(-(((np.hypot(XX[:26, :34] - SX, YY[:26, :34] - SY)) / (4 + 7 * (1 - q))) ** 2)) * 0.8 * (1 - q),
    )
    return img


def saving_playing(st, s, t=0.0, small="Copying it to this box.", **kw):
    return saving(
        st,
        s,
        lambda date, kept, heart_r, flip: playing(st, t, notice=ADDED, foot=small, date=date, kept=kept, heart_r=heart_r, flip=flip, **kw),
    )


def saving_dial(st, s, days, counts, small="Copying it to this box.", **kw):
    return saving(
        st, s, lambda date, kept, heart_r, flip: dial(st, days, counts, say=(ADDED, small), date=date, kept=kept, heart_r=heart_r, **kw)
    )


# ------------------------------------------------------------------ the list
def day(date):
    return f"{date[0]}/{date[1]}/{date[2]}"


def items(kept, here=None, playing_=None):
    """The rows of the Favorites screen, for rows(): (items, each row's own show, how much of each copy is here).
    kept: [(Night, state)], newest first. state: None when the copy is whole, 0 to 1 while it comes, or a text. here: (Night, is it kept?),
    the show of the screen this was opened from. playing_: the Night that is playing."""
    out, looks, full = [], [], []

    def add(name, value, st, flags="", part=None):
        out.append((name, value, flags))
        looks.append(st)
        full.append(part)

    if len(kept) > 1:
        add("Random favorite", f"One of your {len(kept)}", (here or kept[0])[0])
    if here:
        add("Remove this show" if here[1] else "Save this show", f"{day(here[0].v.date)}  {here[0].v.band}", here[0])
    for st, state in kept:
        when = day(st.v.date)
        if state is None:
            text = when + "  " + (", ".join(q for q in (st.p["hall"], places.place_name(st.p)) if q) or "On the road")
        elif isinstance(state, str):
            text = when + "  " + state
        else:
            text = when + ("  Waiting to save" if state <= 0 else f"  Saving {int(state * 100)}%")
        add(st.v.band, text, st, "on" if st is playing_ else "", state if isinstance(state, float) else 0.0 if state is not None else None)
    add("Back", "", (here or kept[0])[0] if (here or kept) else None)
    return out, looks, full


def favorites(st, sel, kept, here=None, playing_=None):
    it, looks, full = items(kept, here, playing_)
    return rows(st, it, sel, [x or st for x in looks], full=full)
