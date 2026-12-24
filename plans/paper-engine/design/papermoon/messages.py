"""Messages and the screens with one job: what the moon is doing is the message."""

import math

import numpy as np
from PIL import Image, ImageDraw

from .core import blur, dim, dot, ease, H, mix, noise1, over, Rand, shift, under, W, XX, YY
from .dial import BASE, bus
from .letters import AMBER, BOLD, CUT, fit_to, flow_lines, INK, lay, line_box, put, TEXT
from .night import laid, layer
from .paper import Sheet
from .record import MR, MX, MY, polar_on, SPIN
from .standing import song, song_rows, strip
from .words import fit_song

# ------------------------------------------------------------------ messages: what the moon is doing is the message
ROAD = 89.0


def message(st, title, small="", keys=(), moon="fallen", t=9.0, amber=False):
    """What happened stands top left, what comes next at the foot. moon: "fallen" (something went wrong), "up" (all is well), "work" (busy: the bus
    is on its way), "set" (good night)."""
    on = dict(fallen=0.34, up=1.0, work=1.0, set=round(max(0, 1 - t / 1.9), 3))[moon]
    img = st.lamp.copy() if on >= 1 else st.lamp * on + st.dark * (1 - on)
    x = np.arange(W, dtype=np.float32)
    ground = st.keep("m2", lambda: ROAD + 1.0 * noise1(Rand(st.seed + 4), x, 2, 50))
    hill = lambda im: Sheet(under(77 + 1.6 * noise1(Rand(st.seed + 3), x, 2, 46)), st.c(0.80), 0.45, 3).lay(im)
    front = lambda im: _message_words(Sheet(under(ground), st.c(0.97), 0.5, 3).lay(im), st, title, small, keys, amber)
    behind = st.keep("m1", lambda: layer(hill))
    before = st.keep(("m3", title, small, tuple(keys), amber), lambda: layer(front))
    cx, cy, r = 128.0, 34.0, 26.0
    if moon == "set":
        cy = 34 + 66 * ease(min(1, t / 2.0))
    if moon == "fallen":  # drop, one bounce, a small rock to the side; the string swings to a stop
        rest, ft, q0 = ROAD + 5 - r - 6, 0.34, 0.25
        if t < q0:
            roll = 0.0
        elif t < q0 + ft:
            p = (t - q0) / ft
            cy, roll = 34 + (rest - 34) * p * p, 0.1 * p
        else:
            q = t - q0 - ft
            b = max(0.0, 1 - q / 0.9)
            cy = rest - 9 * abs(math.sin(min(q, 0.9) / 0.45 * math.pi)) * b * b
            cx += 5 * (1 - math.exp(-q * 4))
            roll = 0.1 + 0.34 * (1 - math.exp(-q * 4) * math.cos(q * 9))
        if t < q0:
            over(img[: int(cy - r), int(cx) : int(cx) + 1], st.c(0.95), np.full((int(cy - r), 1), 0.55, np.float32))
        else:
            q = min(6.0, t - q0)
            sw = 7 * math.exp(-q * 1.3) * math.sin(q * 6.5)
            pts = [(12 + sw * (k / 14) ** 1.7 + (2.0 * math.sin(k * 0.9) if k > 10 else 0), k * 1.4) for k in range(15)]

            def cord():
                im = Image.new("L", (24 * 4, 26 * 4), 0)
                d = ImageDraw.Draw(im)
                d.line([(a * 4, b * 4) for a, b in pts], fill=255, width=4)
                for dx in (-2.2, 0.3, 2.6):
                    d.line([pts[-1][0] * 4, pts[-1][1] * 4, (pts[-1][0] + dx) * 4, (pts[-1][1] + 3.4) * 4], fill=255, width=3)
                return np.asarray(im.resize((24, 26), Image.BOX), np.float32) / 255 * 0.9

            over(img[:26, 116:140], mix(st.c(0.30), INK, 0.2), st.keep("cord", cord) if q >= 6 else cord())
        laid(img, behind)
        polar_on(img, st.ros, cx, cy, r, roll, st.c, lit=0.55, string=0)
    else:
        polar_on(img, st.ros, cx, cy, r, t * SPIN * (1.4 if moon == "work" else 1), st.c, lit=on, string=1)
        laid(img, behind)
    laid(img, before)
    if moon == "work":  # over the hill from right to left, for as long as it takes
        bus(img, st, 176 - (t * 26 + 70) % 192, (BASE - ground).astype(np.float32), 1.0, -1)
    return img


def _message_words(img, st, title, small, keys, amber):
    cap, lines = next(
        (
            (q, l)
            for n in (2, 3)
            for q in ((19, 18, 17, 16, 15) if n == 2 else (15, 14, 13, 12, 11))
            for l, w in [flow_lines(title, CUT, q, 85, n)]
            if w
        ),
        (11, flow_lines(title, CUT, 11, 85, 3)[0]),
    )
    gap = math.ceil(cap * 1.33 + 0.3) - cap  # clears the tail of a p
    for k, ln in enumerate(lines):
        m, x0, y0 = line_box(ln, CUT, cap, 6, 7 + cap + k * (cap + gap))
        lay(img, m, x0, y0, AMBER if amber else INK, 0.6, 2.2, 2)
    foot = []
    if small and keys:
        q = next((c for c in (8.5, 8, 7.5) if TEXT.width(small, c) <= 92), 7)
        put(img, fit_to(small, TEXT, q, 92), TEXT, q, 6, 7 + len(lines) * (cap + gap) + 8, mix(st.c(0.16), INK, 0.5), shadow=0.6)
    elif small:
        q = next((c for c in (8.5, 8, 7.6) if flow_lines(small, TEXT, c, 148, 2)[1]), 7.4)
        foot = [(None, ln) for ln in flow_lines(small, TEXT, q, 148, 2)[0]]
    foot = (foot + list(keys))[:3]
    first = {1: 112.5, 2: 107.0, 3: 101.5}.get(len(foot), 107.0)
    for k, (key, rest) in enumerate(foot):
        yy, xx = first + k * (12.4 if len(foot) == 2 else 11.6), 6
        if key:
            q = next((c for c in (8.5, 8, 7.5) if BOLD.width(key, c, 0.4) + (TEXT.width(rest, c) if rest else 0) <= 144), 7)
            put(img, key, BOLD, q, 6, yy, AMBER, track=0.4)
            xx = 6 + BOLD.width(key, q, 0.4) + 5
        q = next((c for c in (8.5, 8, 7.5, 7, 6.6) if TEXT.width(rest, c) <= 154 - xx), 6.6)  # a Wi-Fi name can be 32 letters long
        put(img, fit_to(rest, TEXT, q, 154 - xx), TEXT, q, xx, yy, INK)
    return img


# ------------------------------------------------------------------ numbers and lights
def bulbs(img, st, n, lit, y=100.0):
    line = lambda x: y + 1.6 * np.sin((x - 20) / 160 * math.pi * 3.0)
    over(img, st.c(0.62), np.clip(1 - np.abs(YY - line(XX) + 1.7) / 0.8, 0, 1) * 0.6)
    for i in range(n):
        x = 8 + i * 144 / (n - 1)
        if i < lit:
            dot(img, x, float(line(x)), 5.6, st.c(0.25), 0.22)
            dot(img, x, float(line(x)), 2.7, mix(st.c(0.08), INK, 0.4))
        else:
            dot(img, x, float(line(x)), 1.7, st.c(0.70))
    return img


def volume(st, v, foot="Turn a knob. SELECT when done."):
    """The lamp is as bright as the music is loud, and so is the string of lights."""
    q = v / 100
    lit = 0.12 + 0.88 * q if v else 0.0
    img = st.lamp * lit + st.dark * (1 - lit)
    polar_on(img, st.ros, MX, MY, MR, q * 2, st.c, lit=lit)
    Sheet(under(np.full(W, 86, np.float32)), st.c(0.96), 0.5, 3).lay(img)
    put(img, "Volume", TEXT, 8.5, 6, 15, mix(st.c(0.16), INK, 0.5), shadow=0.6)
    m, x0, y0 = line_box(str(v), CUT, 46, 4, 70)
    lay(img, m, x0, y0, AMBER if v else INK, 0.6, 2.6, 2)
    bulbs(img, st, 21, 0 if not v else 1 + int(round(q * 20)))
    return put(img, "Muted. Turn a knob." if not v else foot, TEXT, 8, 6, 122, mix(st.c(0.16), INK, 0.5))


def collecting(st, count, band, looks, done, t=0.0):
    """First run: a moon for every band, and each one's lamp comes on when its shows are in."""
    n = len(looks)
    per, r = next((p, q) for most, p, q in ((9, 9, 8.0), (18, 9, 7.6), (27, 9, 7.2), (39, 13, 5.2), (999, 18, 3.8)) if n <= most)
    lanes = -(-n // per)
    step = 154 / per
    pitch = min(step, 2 * r + 1.6)
    top = 113.5 - lanes * pitch

    def still(im):
        Sheet(under(np.full(W, top - 3, np.float32)), st.c(0.97), 0.5, 3).lay(im)
        put(im, "Collecting shows", TEXT, 8.5, 6, 13, mix(st.c(0.16), INK, 0.5), shadow=0.6)
        put(im, "First time only", TEXT, 7, 155, 125.4, mix(st.c(0.4), INK, 0.4), "r")
        for i, nt in enumerate(looks):
            x, y = at(i)
            if i != done:
                polar_on(
                    im, nt.ros, x, y, r, 0, nt.c if i < done else st.c, string=0, lit=1.0 if i < done else 0.0, a=1 if i < done else 0.75
                )
        return im

    at = lambda i: (3 + step * (i % per + 0.5), top + pitch * (i // per + 0.5))
    img = st.keep(("collect", done, n), lambda: still(st.dark.copy())).copy()
    txt = f"{count:,}"
    room = top - 3 - 17
    cap = next((c for c in (40, 36, 34, 32, 30, 28, 26, 24, 22) if CUT.width(txt, c) <= 146 and c <= room - 8), 20)
    m, x0, y0 = line_box(txt, CUT, cap, 5, 17 + (room + cap) / 2)
    lay(img, m, x0, y0, INK, 0.6, 2.4, 2)
    if done < n:
        x, y = at(done)
        s = np.s_[max(0, int(y - r - 6)) : min(H, int(y + r + 7)), max(0, int(x - r - 6)) : min(W, int(x + r + 7))]
        over(img[s], AMBER, np.exp(-np.maximum(np.hypot(XX[s] - x, YY[s] - y) - r, 0) ** 2 / 9) * 0.55)
        polar_on(img, looks[done].ros, x, y, r + 0.8, t * 3, looks[done].c, string=0)
    q = next((c for c in (8.5, 8, 7.5, 7, 6.6, 6.2) if TEXT.width(band, c) <= 92), 6.2)  # "First time only" begins 101 pixels in
    return put(img, fit_to(band, TEXT, q, 92), TEXT, q, 6, 125.4, INK)


def info(st, pairs):
    img = np.zeros((H, W, 3), np.float32) + st.c(0.96)
    over(img, st.c(0.66), np.clip(1 - np.hypot(XX - 170, YY + 8) / 120, 0, 1) ** 2 * 0.9)
    polar_on(img, st.ros, 146, 12, 24, 0.3, st.c, string=0)
    for k, (a, b) in enumerate(pairs):
        y = 12 + k * 31.0
        put(img, a, TEXT, 7.5, 7, y, mix(st.c(0.40), INK, 0.42))
        q = next((c for c in (9, 8.5, 8, 7.5, 7) if TEXT.width(b, c) <= (112 if y < 32 else 146)), 7)
        put(img, fit_to(b, TEXT, q, 112 if y < 32 else 146), TEXT, q, 7, y + 13.5, INK)
    return img


def qr(st, grid, foot):
    """The code on a plain white card, whole pixels and a full quiet margin: a phone has to read it, so nothing touches it."""
    n = len(grid)
    k = 3 if n <= 33 else 2
    size = n * k + 2 * 4 * k
    img = st.lamp * 0.55 + st.dark * 0.45
    polar_on(img, st.ros, 146, 26, 30, 0.2, st.c, lit=0.8)
    x0, y0 = 6, (H - 14 - size) // 2 + 1
    card = np.zeros((H, W), np.float32)
    card[max(0, y0) : y0 + size, x0 : x0 + size] = 1
    dim(img, 1 - blur(shift(card, 1, 2), 3) * (1 - card) * 0.6)
    over(img, (255, 255, 255), card)
    q = np.kron(np.asarray(grid, np.uint8), np.ones((k, k), np.uint8))
    img[y0 + 4 * k : y0 + 4 * k + n * k, x0 + 4 * k : x0 + 4 * k + n * k] = np.where(q[..., None] > 0, 0, 255)
    img[H - 13 :] = st.c(0.97)
    return put(img, foot, TEXT, 8, 6, 124, INK)


# ------------------------------------------------------------------ words over full-screen art
def caption(img, st, k=1.0):
    """The song's name rises over a full-screen scene on the front sheet, and sinks again. k: 0 out of sight, 1 all the way up."""
    if k <= 0:
        return img
    cap, lines = (fit_song(st.v.track) or fit_song(f"Track {st.v.n}"))[0]
    step, base = song_rows(cap, len(lines))
    top = base - (len(lines) - 1) * step - cap - 7
    dy = (H + 4 - top) * (1 - k)

    def words(im):
        Sheet(under(np.full(W, top, np.float32)), st.c(0.97), 0.5, 4, lip=0.10).lay(im)
        song(im, st)
        strip(im, st)

    return laid(img, st.keep(("caption", st.v.track, st.v.n, round(st.v.frac * 30)), lambda: layer(words)), dy)
