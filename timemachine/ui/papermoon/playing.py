"""Playing."""

from .core import over
from .night import layer
from .record import MR, MX, MY, polar_on, SPIN
from .standing import band_line, date_block, song, strip
from .words import fit_sign


# ------------------------------------------------------------------ Playing
def playing(
    st,
    t=0.0,
    turn=0,
    flip=1.0,
    rot=None,
    frac=None,
    page=0,
    notice=None,
    lamp=1.0,
    color=None,
    foot=None,
    date=True,
    kept=None,
    heart_r=5.2,
    n=None,
):
    """notice: a text for the sign in place of the show's own. lamp: 1 on, 0 off. foot: other words in place of the song.
    n, frac: for the strip, when it should show another place than the show is at."""
    v = st.v
    frac = round((v.frac if frac is None else frac) * 30) / 30
    img = st.lamp.copy() if lamp >= 1 else st.lamp * lamp + st.dark * (1 - lamp)
    polar_on(img, st.ros, MX, MY, MR, t * SPIN if rot is None else rot, st.c, lit=lamp)
    turns = st.turns
    now, old = turns[turn % len(turns)], turns[(turn - 1) % len(turns)]
    if notice:
        now, old = fit_sign(notice)[0], turns[turn % len(turns)] if flip < 1 else None
    still = flip >= 1 and lamp in (0.0, 1.0)

    def scenery(im):
        far, hall, front, windows, dots = st.town()
        far.lay(im)
        if dots is not None:
            over(im, st.c(0.12), dots * 0.8)
        hall.lay(im)
        st.lights(im, windows, lamp)
        front.lay(im)
        if still:  # the sign is the nearest thing on the stage: nothing grows in front of its words
            st.sign(im, now, on=lamp if not notice else 1.0, color=color)

    if lamp in (0.0, 1.0):
        k, c = st.keep(("scene", now if still else None, lamp, color), lambda: layer(scenery))
        img *= k
        img += c
    else:  # on its way down or up, or paused: this one is not needed again
        scenery(img)
    if not still:
        st.sign(img, now, flip, old, on=lamp if not notice else 1.0, color=color)
    if lamp > 0:
        st.weather(img, t, lamp)

    def words(im):
        if date:
            band_line(im, st, kept=kept, heart_r=heart_r)
            date_block(im, v.date)
        song(im, st, page, text=foot)
        strip(im, st, frac, n=n)

    k, c = st.keep(("words", frac, n, page, foot, v.n, v.track, date, v.kept if kept is None else kept, heart_r), lambda: layer(words))
    img *= k
    img += c
    return img
